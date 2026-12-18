"""Gera os arquivos que o site lê (web/data/*.json) e a planilha de lotes."""
from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from .enrich import desconto
from .models import MODALIDADES, OCUPACAO, TIPOS, Lote
from .util import agora

# Campos de cada lote no índice compacto (lista em vez de objeto: ~40% menor).
CAMPOS = [
    "id", "tipo", "uf", "cidade", "bairro", "endereco", "titulo", "area", "quartos", "vagas",
    "pracas", "avaliacao", "modalidade", "banco", "comitente", "fonte", "ocupacao", "flags",
    "lat", "lng", "geo", "foto", "url", "incluido", "processo", "edital", "matricula_url",
    "div_iptu", "div_cond", "leiloeiro", "matricula", "comissao", "tambem_em",
]
# flags: 1 FGTS · 2 financiamento · 4 parcelamento · 8 tem matrícula · 16 tem edital
#        32 "não aceita FGTS" explícito · 64 Caixa: em disputa (com proposta)


def _flags(l: Lote) -> int:
    f = 0
    f |= 1 if l.aceita_fgts else 0
    f |= 2 if l.aceita_financiamento else 0
    f |= 4 if l.aceita_parcelamento else 0
    f |= 8 if (l.matricula_url or l.matricula) else 0
    f |= 16 if l.edital_url else 0
    f |= 32 if l.aceita_fgts is False else 0
    f |= 64 if l.extras.get("em_disputa") else 0
    return f


def _min(dt: datetime | None) -> int | None:
    return int(dt.timestamp() // 60) if dt else None


def linha(l: Lote, fontes_idx: dict) -> list:
    area = l.area_privativa or l.area_total or l.area_terreno
    return [
        l.id_origem, TIPOS.index(l.tipo) if l.tipo in TIPOS else TIPOS.index("Outros"),
        l.uf, l.cidade, l.bairro, l.endereco, l.titulo, round(area, 2) if area else None,
        l.quartos, l.vagas,
        [[p.numero, _min(p.data), p.valor] for p in l.pracas],
        l.avaliacao, MODALIDADES.index(l.modalidade) if l.modalidade in MODALIDADES else None,
        l.banco, l.comitente, fontes_idx[l.fonte],
        OCUPACAO.index(l.ocupacao) if l.ocupacao in OCUPACAO else 2, _flags(l),
        l.lat, l.lng, 1 if l.geo_precisao == "endereco" else 0,
        (l.fotos or [None])[0], l.url,
        int(l.incluido_em.timestamp() // 86400) if l.incluido_em else None,
        l.processo, l.edital_url, l.matricula_url, l.divida_iptu, l.divida_condominio, l.leiloeiro,
        l.matricula, l.extras.get("comissao_pct"), [x["url"] for x in l.extras.get("tambem_em", [])] or None,
    ]


# Campos de texto que se repetem muito: viram índice numa tabela (o arquivo fica bem menor
# com dezenas de milhares de lotes). O site desfaz isso em decodificar().
REPETIDOS = ("cidade", "bairro", "banco", "comitente", "leiloeiro", "div_iptu", "div_cond")


def compactar(dados: dict) -> None:
    pos = {c: dados["campos"].index(c) for c in REPETIDOS}
    tabelas = {c: [] for c in REPETIDOS}
    idx = {c: {} for c in REPETIDOS}
    i_url, i_fonte = dados["campos"].index("url"), dados["campos"].index("fonte")
    for r in dados["lotes"]:
        for c, i in pos.items():
            v = r[i]
            if v is not None:
                if v not in idx[c]:
                    idx[c][v] = len(tabelas[c])
                    tabelas[c].append(v)
                r[i] = idx[c][v]
        dom = dados["fontes"][r[i_fonte]]["dominio"]
        u = r[i_url] or ""
        for pre in (f"https://{dom}", f"https://www.{dom}"):
            if u.startswith(pre + "/"):
                r[i_url] = ("~" if pre.startswith("https://www.") else "^") + u[len(pre):]
                break
    dados["tabelas"] = tabelas


def exportar(lotes: list[Lote], fontes: list[dict], destino: Path, amostra: bool = False, marcas: dict | None = None) -> dict:
    destino.mkdir(parents=True, exist_ok=True)
    nomes = {f["dominio"]: f for f in fontes}
    usadas = sorted({l.fonte for l in lotes})
    fontes_idx = {d: i for i, d in enumerate(usadas)}
    dados = {
        "gerado_em": agora().isoformat(timespec="minutes"),
        "amostra": amostra,
        "campos": CAMPOS,
        "tipos": TIPOS,
        "modalidades": MODALIDADES,
        "ocupacao": OCUPACAO,
        "fontes": [{"dominio": d, "nome": (marcas or {}).get(d) or nomes.get(d, {}).get("marca") or nomes.get(d, {}).get("nome") or d} for d in usadas],
        "lotes": [linha(l, fontes_idx) for l in lotes],
    }
    compactar(dados)
    (destino / "lotes.json").write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")))

    hoje = agora()
    descontos = [d for l in lotes if (d := desconto(l, hoje)[0]) is not None]
    stats = {
        "gerado_em": dados["gerado_em"],
        "lotes": len(lotes),
        "fontes_com_lotes": len(usadas),
        "fontes_monitoradas": len(fontes),
        "cidades": len({(l.uf, l.cidade) for l in lotes}),
        "ufs": len({l.uf for l in lotes if l.uf}),
        "desconto_mediano": sorted(descontos)[len(descontos) // 2] if descontos else None,
        "por_uf": Counter(l.uf for l in lotes),
        "por_tipo": Counter(l.tipo for l in lotes),
        "por_modalidade": Counter(l.modalidade or "Não informada" for l in lotes),
        "por_fonte": Counter(l.fonte for l in lotes),
    }
    (destino / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1))
    return stats


def exportar_fontes(fontes: list[dict], destino: Path) -> None:
    destino.mkdir(parents=True, exist_ok=True)
    publicos = ["dominio", "nome", "marca", "tipo", "ufs", "origem", "no_leilaoaqui", "lotes_leilaoaqui",
                "no_leilaoimovel", "status", "plataforma", "requer_ip_br", "leiloeiros", "ultima_coleta", "lotes_coletados"]
    enxuto = [{k: f.get(k) for k in publicos} for f in fontes]
    (destino / "fontes.json").write_text(json.dumps(enxuto, ensure_ascii=False, separators=(",", ":")))
    exportar_tribunais(destino)


def exportar_tribunais(destino: Path) -> None:
    """Levantamento dos tribunais (sources/tribunais.csv) para a página Fontes."""
    import csv
    arq = Path(__file__).resolve().parents[2] / "sources" / "tribunais.csv"
    if arq.exists():
        with open(arq, encoding="utf-8") as f:
            linhas = [{k: r[k] for k in ("sigla", "nome", "ramo", "uf", "site", "pagina_leiloes", "conector", "situacao", "notas")}
                      for r in csv.DictReader(f)]
        (destino / "tribunais.json").write_text(json.dumps(linhas, ensure_ascii=False, separators=(",", ":")))


def planilha_csv(lotes: list[Lote], arq: Path) -> None:
    """CSV (UTF-8 com BOM, separador ;) que abre direto no Excel."""
    hoje = agora()
    with open(arq, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["UF", "Cidade", "Bairro", "Tipo", "Título", "Área (m²)", "Quartos", "Lance mínimo",
                    "Avaliação", "Desconto", "Próximo encerramento", "Modalidade", "Comitente", "Fonte", "Link"])
        for l in lotes:
            p = l.proxima_praca(hoje)
            dsc, _ = desconto(l, hoje)
            w.writerow([l.uf, l.cidade, l.bairro, l.tipo, l.titulo,
                        l.area_privativa or l.area_total or l.area_terreno or "", l.quartos or "",
                        l.lance_minimo(hoje) or "", l.avaliacao or "", f"{dsc:.0%}" if dsc else "",
                        p.data.strftime("%d/%m/%Y %H:%M") if p and p.data else "",
                        l.modalidade or "", l.comitente or "", l.fonte, l.url])
