"""Orquestra a coleta: fontes → conectores → lotes parciais → consolidação → arquivos do site."""
from __future__ import annotations

import gzip
import json
import logging
import time
from concurrent.futures import TimeoutError as FuturesTimeout, ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from .enrich import finalizar
from . import export, registry
from .connectors import CONECTORES
from .dedupe import deduplicar
from .http import Bloqueado, Http
from .models import Lote, Praca
from .util import BRT, agora

log = logging.getLogger("hasta.pipeline")
RAIZ = Path(__file__).resolve().parents[2]
PERFIS = RAIZ / "sources" / "perfis"


def perfil(dominio: str) -> dict:
    arq = PERFIS / f"{dominio}.json"
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}


def lote_de_dict(d: dict) -> Lote:
    d = dict(d)
    d["pracas"] = [Praca(p["n"], datetime.fromisoformat(p["data"]) if p.get("data") else None, p.get("valor")) for p in d.get("pracas", [])]
    for k in ("visto_em", "incluido_em"):
        d[k] = datetime.fromisoformat(d[k]) if d.get(k) else None
    return Lote(**d)


# ---------------------------------------------------------------------------- coleta
def coletar_fonte(fonte: dict, opcoes: dict) -> tuple[list[Lote], dict]:
    p = perfil(fonte["dominio"])
    nome = p.get("conector") or fonte.get("conector") or "generico"
    cls = CONECTORES.get(nome, CONECTORES["generico"])
    http = Http(intervalo=p.get("intervalo", 1.5), proxy_br=cls.requer_ip_br or fonte.get("requer_ip_br"))
    con = cls(http, fonte, p, **opcoes)
    ini, lotes, erro = time.monotonic(), [], None
    limite_s = p.get("tempo_max_s", opcoes.get("tempo_max_s", 600))
    con.prazo = ini + limite_s  # os conectores consultam isto antes de cada página
    try:
        for l in con.coletar():
            lotes.append(l)
            if time.monotonic() - ini > limite_s:
                con.avisar(f"tempo máximo de {limite_s}s atingido")
                break
    except Bloqueado as e:
        erro = f"bloqueado: {e}"
    except Exception as e:  # noqa: BLE001
        erro = f"{type(e).__name__}: {e}"
    finally:
        http.fechar()
    saude = {"dominio": fonte["dominio"], "conector": nome, "lotes": len(lotes), "erro": erro,
             "avisos": con.avisos[-10:], "duracao_s": round(time.monotonic() - ini, 1), "quando": agora().isoformat(timespec="minutes")}
    log.info("%s: %d lotes%s", fonte["dominio"], len(lotes), f" (erro: {erro})" if erro else "")
    return lotes, saude


def coletar(fontes: list[dict], saida: Path, rotulo: str = "parcial", trabalhadores: int = 8,
            prazo_min: float | None = None, **opcoes) -> dict:
    """Coleta as fontes em paralelo. Com `prazo_min`, para de esperar depois desse tempo: as fontes
    que travaram ficam registradas na saúde e o resto é gravado normalmente."""
    saida.mkdir(parents=True, exist_ok=True)
    arq_conh = saida.parent / "conhecidos.json.gz"
    if arq_conh.exists() and "conhecidos" not in opcoes:
        opcoes["conhecidos"] = set(json.loads(gzip.open(arq_conh, "rt").read()))
    arq_lotes = saida / f"{rotulo}.jsonl.gz"
    saude, total = [], 0
    limite = time.monotonic() + prazo_min * 60 if prazo_min else None
    ex = ThreadPoolExecutor(trabalhadores)
    futuros = {ex.submit(coletar_fonte, fo, opcoes): fo for fo in fontes}
    with gzip.open(arq_lotes, "wt", encoding="utf-8") as f:
        try:
            for fut in as_completed(futuros, timeout=(limite - time.monotonic()) if limite else None):
                lotes, s = fut.result()
                saude.append(s)
                for l in lotes:
                    f.write(json.dumps(l.to_dict(), ensure_ascii=False) + "\n")
                total += len(lotes)
        except FuturesTimeout:
            for fut, fo in futuros.items():
                if not fut.done():
                    fut.cancel()
                    saude.append({"dominio": fo["dominio"], "conector": fo.get("conector"), "lotes": 0,
                                  "erro": f"travou: passou do prazo de {prazo_min:g} min da parte", "avisos": [],
                                  "duracao_s": None, "quando": agora().isoformat(timespec="minutes")})
            log.warning("prazo da parte esgotado; %d fontes abandonadas", sum(1 for x in futuros if not x.done()))
    ex.shutdown(wait=False, cancel_futures=True)
    (saida / f"{rotulo}.saude.json").write_text(json.dumps(saude, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"fontes": len(fontes), "lotes": total, "travadas": sum(1 for x in saude if (x.get("erro") or "").startswith("travou"))}


# ---------------------------------------------------------------------------- consolidação
def consolidar(parciais: Path, estado_arq: Path, web_data: Path, registro_csv: Path) -> dict:
    lotes: list[Lote] = []
    for arq in sorted(parciais.glob("*.jsonl.gz")):
        with gzip.open(arq, "rt", encoding="utf-8") as f:
            # as regras de limpeza valem também para o que foi coletado antes delas
            lotes.extend(finalizar(lote_de_dict(json.loads(linha))) for linha in f if linha.strip())
    saude = {}
    for arq in sorted(parciais.glob("*.saude.json")):
        for s in json.loads(arq.read_text(encoding="utf-8")):
            saude[s["dominio"]] = s

    # estado anterior: guarda a 1ª vez que vimos cada lote e o histórico de valores
    estado = json.loads(gzip.open(estado_arq, "rt").read()) if estado_arq.exists() else {}
    hoje = agora()
    for l in lotes:
        e = estado.setdefault(l.id_origem, {"incluido_em": hoje.isoformat(), "valores": []})
        l.incluido_em = datetime.fromisoformat(e["incluido_em"])
        v = l.lance_minimo(hoje)
        if v and (not e["valores"] or e["valores"][-1][1] != v):
            e["valores"].append([hoje.date().isoformat(), v])
        e["visto_em"] = hoje.isoformat()
    # esquece o que não aparece há 120 dias
    limite = hoje.timestamp() - 120 * 86400
    estado = {k: v for k, v in estado.items() if datetime.fromisoformat(v.get("visto_em", v["incluido_em"])).timestamp() > limite}
    estado_arq.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(estado_arq, "wt") as f:
        f.write(json.dumps(estado))

    completos = {x for l in lotes if l.cidade and l.pracas and any(p.valor for p in l.pracas) for x in (l.id_origem, l.url)}
    with gzip.open(estado_arq.parent / "conhecidos.json.gz", "wt") as f:
        f.write(json.dumps(sorted(completos)))
    antes = len(lotes)
    lotes = deduplicar(lotes)
    fontes = registry.carregar(registro_csv)
    for f in fontes:  # situação de cada fonte conforme a última coleta
        s = saude.get(f["dominio"])
        if not s:
            continue
        f["ultima_coleta"] = s["quando"]
        f["lotes_coletados"] = s["lotes"]
        if s["erro"] and s["erro"].startswith("bloqueado"):
            f["status"] = "bloqueada"
        elif s["erro"]:
            f["status"] = "erro"
        elif s["lotes"]:
            f["status"] = "ativo"
        else:
            f["status"] = "sem_lotes_agora"
    registry.salvar(fontes, registro_csv)
    stats = export.exportar(lotes, fontes, web_data)
    export.exportar_fontes(fontes, web_data)
    export.planilha_csv(lotes, web_data / "hasta-vista-imoveis.csv")
    stats["duplicados_unidos"] = antes - len(lotes)
    return stats
