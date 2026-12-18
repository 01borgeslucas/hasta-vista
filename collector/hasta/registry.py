"""Registro de fontes: junta a planilha de leiloeiros (2 abas), a lista do Leilão Aqui,
os parceiros do Leilão Imóvel e a curadoria (bancos, governo, tribunais, plataformas).

Saída: sources/registry.csv (fonte da verdade, versionada) + web/data/fontes.json.
"""
from __future__ import annotations

import csv
from urllib.parse import urlparse
import difflib
import re
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
REF = RAIZ / "sources" / "ref"

_PALAVRAS_LEILAO = re.compile(
    r"leil|lance|hasta|arremat|bid|praca|\.lel\.br|\.leilao\.br|martelo|pregao|judicia|alienajud|leilo", re.I
)
_SUFIXOS = ("com", "net", "org", "lel", "leilao", "adv", "gov", "jus", "eco", "srv", "inf", "art", "blog")


def dominio(url: str | None) -> str | None:
    if not url:
        return None
    u = str(url).strip().lower()
    u = re.sub(r"^https?://", "", u).split("/")[0].strip().strip(".")
    u = re.sub(r"^www\d?\.", "", u)
    return u if "." in u and " " not in u else None


def base(d: str) -> str:
    p = d.split(".")
    if len(p) >= 3 and p[-1] == "br" and p[-2] in _SUFIXOS:
        return ".".join(p[-3:])
    return ".".join(p[-2:])


_SUFIXOS_MARCA = [("leiloeiros", " Leiloeiros"), ("leiloeira", " Leiloeira"), ("leiloeiro", " Leiloeiro"),
                  ("leiloes", " Leilões"), ("leilao", " Leilão"), ("leiloesjudiciais", " Leilões Judiciais")]


def marca_do_dominio(d: str) -> str:
    """'megaleiloes.com.br' -> 'Mega Leilões'; 'leilao.sodresantoro.com.br' -> 'Sodresantoro'."""
    partes = d.split(".")
    s = partes[1] if partes[0] in ("leilao", "leiloes", "mercado", "www", "site") and len(partes) > 2 else partes[0]
    for suf, rep in sorted(_SUFIXOS_MARCA, key=lambda x: -len(x[0])):
        if s.endswith(suf) and len(s) > len(suf):
            s = s[: -len(suf)] + rep
            break
    return " ".join(w[:1].upper() + w[1:] for w in s.replace("-", " ").split())


def _sites(celula) -> list[str]:
    if not celula:
        return []
    partes = re.split(r"[\s;,|]+|/(?=www|http)", str(celula))
    return [d for p in partes if (d := dominio(p))]


def ler_planilha(xlsx: Path) -> dict[str, dict]:
    """Lê as duas abas e devolve {dominio: {ufs, leiloeiros, abas}}."""
    import openpyxl

    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    sites: dict[str, dict] = defaultdict(lambda: {"ufs": set(), "leiloeiros": [], "abas": set()})
    for ws in wb.worksheets:
        linhas = ws.iter_rows(values_only=True)
        cab = [str(c or "") for c in next(linhas)]
        col_site = [i for i, c in enumerate(cab) if c.lower().startswith("site")]
        col_uf = next(i for i, c in enumerate(cab) if c.upper().startswith("UF"))
        col_nome = cab.index("Nome")
        col_mat = next((i for i, c in enumerate(cab) if c.lower().startswith("matr")), None)
        for r in linhas:
            if not any(r):
                continue
            ufs = {u.strip() for u in re.split(r"[,;/ ]+", str(r[col_uf] or "")) if len(u.strip()) == 2}
            for c in col_site:
                for d in _sites(r[c]):
                    s = sites[d]
                    s["ufs"] |= ufs
                    s["abas"].add(ws.title)
                    nome = str(r[col_nome] or "").strip().title()
                    if nome and nome not in s["leiloeiros"]:
                        s["leiloeiros"].append(nome)
                    if col_mat is not None and r[col_mat]:
                        s.setdefault("matriculas", set()).add(str(r[col_mat]))
    return sites


def ler_leilaoaqui() -> dict[str, int]:
    arq = sorted(REF.glob("leilaoaqui_sites_*.txt"))[-1]
    out = {}
    for l in arq.read_text(encoding="utf-8").splitlines():
        if l.strip() and not l.startswith("#"):
            d, n = l.split("|")
            out[d.strip()] = int(n)
    return out


def ler_leilaoimovel() -> dict[str, str]:
    arq = sorted(REF.glob("leilaoimovel_parceiros_*.txt"))[-1]
    out = {}
    for l in arq.read_text(encoding="utf-8").splitlines():
        if l.strip() and not l.startswith("#"):
            d, n = l.split("|", 1)
            out[d.strip()] = n.strip()
    return out


def ler_curadoria() -> list[dict]:
    with open(RAIZ / "sources" / "curadoria.csv", encoding="utf-8") as f:
        cur = list(csv.DictReader(f))
    return cur + ler_tribunais()


def ler_tribunais() -> list[dict]:
    """Fontes vindas do levantamento dos tribunais (sources/tribunais.csv). Para os TRTs entram
    duas: a consulta pública de leilões do Exe-PJe e, quando existe, a página de leilões do
    tribunal (usada para descobrir os sites dos leiloeiros credenciados)."""
    arq = RAIZ / "sources" / "tribunais.csv"
    if not arq.exists():
        return []
    saida = []
    with open(arq, encoding="utf-8") as f:
        for t in csv.DictReader(f):
            base_ = {"tipo": "tribunal", "ufs": t["uf"].replace(" ", ","), "notas": t["notas"]}
            if t["conector"] == "exe_pje":
                saida.append({**base_, "dominio": t["fonte_dominio"], "nome": f"{t['sigla']} – consulta de leilões (Exe-PJe)",
                              "url_inicial": f"https://{t['fonte_dominio']}/exe-pje/consulta-publica/leilao-judicial",
                              "requer_ip_br": "sim", "conector": "exe_pje"})
                if t["pagina_leiloes"]:
                    dom = urlparse(t["pagina_leiloes"]).netloc.removeprefix("www.")
                    saida.append({**base_, "dominio": dom, "nome": f"{t['sigla']} – página de leilões",
                                  "url_inicial": t["pagina_leiloes"], "requer_ip_br": "nao", "conector": "descoberta"})
            else:
                dom = t["fonte_dominio"].removeprefix("www.")
                saida.append({**base_, "dominio": dom, "nome": f"{t['sigla']} – {t['nome']}",
                              "url_inicial": t["pagina_leiloes"] or f"https://{t['site']}/",
                              "requer_ip_br": t["requer_ip_br"], "conector": t["conector"]})
    return saida


def montar(xlsx: Path | None) -> list[dict]:
    planilha = ler_planilha(xlsx) if xlsx else {}
    la = ler_leilaoaqui()
    li = ler_leilaoimovel()
    cur = {c["dominio"]: c for c in ler_curadoria()}
    la_base = defaultdict(list)
    for d in la:
        la_base[base(d)].append(d)

    todos = set(planilha) | set(la) | set(li) | set(cur)
    reg = []
    for d in sorted(todos):
        p = planilha.get(d)
        c = cur.get(d)
        na_la = d in la or bool(la_base.get(base(d)))
        lotes_la = la.get(d, max((la[x] for x in la_base.get(base(d), [])), default=None))
        origem = [o for o, ok in (("planilha", p), ("leilaoaqui", d in la), ("leilaoimovel", d in li),
                                  ("curadoria", c)) if ok]
        if c:
            tipo = c["tipo"]
            status = {"descoberta": "descoberta", "nenhum": "referencia"}.get(c.get("conector"), "ativo")
        elif d in la:
            tipo, status = "leiloeiro", "ativo" if la[d] > 0 else "sem_lotes_agora"
        elif _PALAVRAS_LEILAO.search(d):
            tipo, status = "leiloeiro", "a_validar"
        else:
            tipo, status = "outro", "a_validar"
        reg.append({
            "dominio": d,
            "nome": (c or {}).get("nome") or li.get(d) or (", ".join(p["leiloeiros"][:2]) if p else None),
            "marca": (c or {}).get("nome") or li.get(d) or marca_do_dominio(d),
            "tipo": tipo,
            "ufs": "BR" if c and c.get("ufs") == "BR" else ",".join(sorted(p["ufs"])) if p else (c or {}).get("ufs", ""),
            "origem": "+".join(origem),
            "no_leilaoaqui": na_la,
            "lotes_leilaoaqui": lotes_la,
            "no_leilaoimovel": d in li,
            "status": status,
            "plataforma": None,
            "requer_ip_br": (c or {}).get("requer_ip_br") == "sim",
            "conector": (c or {}).get("conector") or "generico",
            "url_inicial": (c or {}).get("url_inicial") or f"https://{d}/",
            "leiloeiros": "; ".join(p["leiloeiros"]) if p else "",
            "matriculas": "; ".join(sorted(p.get("matriculas", []))) if p else "",
            "notas": (c or {}).get("notas", ""),
        })
    _marcar_erros_de_digitacao(reg)
    return reg


def _marcar_erros_de_digitacao(reg: list[dict]) -> None:
    """Mesmo leiloeiro com dois domínios quase iguais (ex.: focoleileos x focoleiloes): marca o
    provável erro para o validador conferir primeiro."""
    por_pessoa = defaultdict(list)
    for r in reg:
        for n in filter(None, (r["leiloeiros"] or "").split("; ")):
            por_pessoa[n].append(r)
    for regs in por_pessoa.values():
        for a in regs:
            for b in regs:
                if a is b or a["dominio"] == b["dominio"]:
                    continue
                if difflib.SequenceMatcher(None, a["dominio"], b["dominio"]).ratio() > 0.9:
                    for x in (a, b):
                        aviso = "Possível variação/erro de digitação de outro domínio do mesmo leiloeiro."
                        if x["origem"] == "planilha" and aviso not in x["notas"]:
                            x["notas"] = (x["notas"] + " " + aviso).strip()


def salvar(reg: list[dict], arq: Path) -> None:
    arq.parent.mkdir(parents=True, exist_ok=True)
    with open(arq, "w", newline="", encoding="utf-8") as f:
        campos = list(dict.fromkeys(k for r in reg for k in r))
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        w.writerows(reg)


def carregar(arq: Path) -> list[dict]:
    with open(arq, encoding="utf-8") as f:
        regs = list(csv.DictReader(f))
    for r in regs:
        for k in ("no_leilaoaqui", "no_leilaoimovel", "requer_ip_br"):
            r[k] = str(r.get(k)).lower() in ("true", "1", "sim")
        r["lotes_leilaoaqui"] = int(r["lotes_leilaoaqui"]) if r.get("lotes_leilaoaqui") not in (None, "", "None") else None
    return regs
