"""Validador de fontes: visita a página inicial de cada site do registro e anota se está no ar,
para onde redireciona, se parece site de leilão, se fala de imóveis e qual plataforma usa.

Roda toda semana (ou sob demanda). Saída: sources/validacao.csv e atualização do registro.
"""
from __future__ import annotations

import csv
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

from . import fingerprint, registry
from .extract import paginas
from .http import UA

log = logging.getLogger("hasta.validar")


def visitar(fonte: dict) -> dict:
    d = fonte["dominio"]
    out = {"dominio": d, "no_ar": False, "status_http": None, "final": None, "titulo": None, "plataforma": None,
           "rodape": None, "parece_leilao": False, "fala_de_imoveis": False, "erro": None}
    for url in (f"https://{d}/", f"https://www.{d}/", f"http://{d}/"):
        try:
            r = requests.get(url, timeout=20, headers={"User-Agent": UA}, allow_redirects=True)
        except requests.RequestException as e:
            out["erro"] = type(e).__name__
            continue
        out.update(no_ar=r.status_code < 400, status_http=r.status_code, final=r.url)
        if r.status_code < 400:
            html = r.text[:600000]
            fp = fingerprint.detectar(html)
            doc = paginas.sopa(html)
            out.update(plataforma=fp["plataforma"], parece_leilao=fp["parece_leilao"], fala_de_imoveis=fp["fala_de_imoveis"],
                       titulo=(doc.title.get_text(strip=True)[:120] if doc.title else None),
                       rodape=paginas.plataforma_por_rodape(doc), erro=None)
            break
    return out


def validar(registro_csv: Path, saida_csv: Path, somente_status: tuple = ("a_validar",), limite: int | None = None, trabalhadores: int = 16) -> list[dict]:
    fontes = registry.carregar(registro_csv)
    alvo = [f for f in fontes if not somente_status or f["status"] in somente_status][: limite or None]
    with ThreadPoolExecutor(trabalhadores) as ex:
        res = list(ex.map(visitar, alvo))
    por_dom = {r["dominio"]: r for r in res}
    for f in fontes:
        r = por_dom.get(f["dominio"])
        if not r:
            continue
        f["plataforma"] = r["plataforma"] or f.get("plataforma")
        final = urlparse(r["final"] or "").netloc.replace("www.", "")
        if not r["no_ar"]:
            f["status"] = "fora_do_ar"
        elif final and final != f["dominio"]:
            f["status"] = "redireciona"
            f["notas"] = (f.get("notas", "") + f" Redireciona para {final}.").strip()
        elif not r["parece_leilao"]:
            f["status"] = "nao_parece_leilao"
        else:
            f["status"] = "a_coletar" if f["status"] == "a_validar" else f["status"]
    registry.salvar(fontes, registro_csv)
    saida_csv.parent.mkdir(parents=True, exist_ok=True)
    with open(saida_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(res[0].keys()) if res else ["dominio"])
        w.writeheader()
        w.writerows(res)
    return res


def agrupar_plataformas(validacao_csv: Path) -> list[tuple[str, int]]:
    """Ranking de plataformas e textos de rodapé — mostra onde um conector novo rende mais."""
    from collections import Counter
    c = Counter()
    with open(validacao_csv, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            chave = r.get("plataforma") or (("rodapé: " + re.sub(r"\s+", " ", r["rodape"]).lower()) if r.get("rodape") else None)
            if chave:
                c[chave] += 1
    return c.most_common(40)


# ---------------------------------------------------------------- descoberta a partir dos tribunais
_PARECE_LEILOEIRO = re.compile(r"leil|hasta|lance|arremat|\.lel\.br$|pregao|praca", re.I)
_LINK_INTERNO_LEILAO = re.compile(r"leil|hasta|leiloeir|credenciad|edital|calend", re.I)
_IGNORAR = re.compile(r"(gov\.br|jus\.br|mp\.br|leg\.br|facebook|instagram|youtube|twitter|x\.com|linkedin|whatsapp|google|"
                      r"apple|microsoft|adobe|wikipedia|gstatic|w3\.org|cnj|tst\.jus)", re.I)


def descobrir(fonte: dict, http=None, profundidade: int = 1) -> set[str]:
    """Visita a página de leilões de um tribunal (e as páginas internas ligadas a leilão) e
    devolve os domínios de sites de leiloeiros encontrados nos links."""
    from .extract.paginas import sopa
    from .http import Bloqueado, Http
    from .registry import dominio as dom_de

    http = http or Http(intervalo=1.0)
    achados, visitadas = set(), set()
    fila = [(fonte["url_inicial"], 0)]
    casa = urlparse(fonte["url_inicial"]).netloc
    while fila and len(visitadas) < 12:
        url, nivel = fila.pop(0)
        if url in visitadas:
            continue
        visitadas.add(url)
        try:
            html = http.get(url)
        except (Bloqueado, Exception):  # noqa: BLE001 - página fora do ar ou bloqueada: segue com as outras
            continue
        doc = sopa(html)
        for a in doc.find_all("a", href=True):
            alvo = urljoin(url, a["href"])
            p = urlparse(alvo)
            if p.scheme not in ("http", "https") or not p.netloc:
                continue
            if p.netloc.endswith(casa.removeprefix("www.")):
                rot = (a.get_text(" ", strip=True) + " " + p.path)
                if nivel < profundidade and _LINK_INTERNO_LEILAO.search(rot) and not p.path.lower().endswith((".pdf", ".ods", ".xls", ".xlsx")):
                    fila.append((alvo, nivel + 1))
                continue
            d = dom_de(alvo)
            if d and not _IGNORAR.search(d) and _PARECE_LEILOEIRO.search(d):
                achados.add(d)
    return achados


def descobrir_todas(registro_csv: Path, trabalhadores: int = 8) -> dict[str, list[str]]:
    """Roda a descoberta nas fontes de tribunais e acrescenta ao registro os sites novos."""
    from .registry import carregar, marca_do_dominio, salvar

    fontes = carregar(registro_csv)
    conhecidos = {f["dominio"] for f in fontes}
    alvo = [f for f in fontes if f["status"] == "descoberta"]
    novos: dict[str, list[str]] = {}
    with ThreadPoolExecutor(trabalhadores) as ex:
        for f, achados in zip(alvo, ex.map(descobrir, alvo)):
            for d in sorted(achados - conhecidos):
                novos.setdefault(d, []).append(f["nome"].split(" – ")[0])
    for d, quem in novos.items():
        fontes.append({"dominio": d, "nome": marca_do_dominio(d), "marca": marca_do_dominio(d), "tipo": "leiloeiro",
                       "ufs": "", "origem": "tribunal:" + "+".join(sorted(set(quem))), "no_leilaoaqui": False,
                       "lotes_leilaoaqui": None, "no_leilaoimovel": False, "status": "a_validar", "plataforma": None,
                       "requer_ip_br": False, "conector": "generico", "url_inicial": f"https://{d}/", "leiloeiros": "",
                       "matriculas": "", "notas": "Encontrado na página de leilões do tribunal."})
    if novos:
        salvar(fontes, registro_csv)
    return novos
