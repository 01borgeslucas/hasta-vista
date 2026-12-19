"""Estrutura das páginas: links de lotes, texto de cada cartão, paginação, JSON-LD e fotos.

A ideia central: numa página de listagem, os links que levam a lotes têm o mesmo "formato"
(ex.: /lote/12345/apartamento-... ou /imovel/sp/santos/.../38519-241131). Agrupamos os links
pelo formato (dígitos viram #) e o grupo mais frequente com cara de lote é a lista de lotes.
O "cartão" de cada lote é o menor bloco da página que contém o link dele e de nenhum outro.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Tag

_CARA_DE_LOTE = re.compile(r"/(lote|lotes|imovel|imoveis|item|oferta|produto|bem|detalhe|leilao|leiloes)[/-]", re.I)
_NAO_LOTE = re.compile(r"(login|cadastr|contato|sobre|faq|blog|noticia|edital\.pdf|politica|termos|whatsapp|facebook|instagram|youtube|mailto:|tel:|javascript:|#)", re.I)
_PAGINACAO = re.compile(r"([?&](pagina|page|pg|p|pageNumber|imoveis)=\d+|/pagina/\d+|/page/\d+)", re.I)


def sopa(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def formato(url: str) -> str:
    p = urlparse(url)
    caminho = re.sub(r"\d+", "#", p.path)
    caminho = re.sub(r"/[^/]*[a-z][^/]*-[^/]*(?=/|$)", "/{slug}", caminho)  # trechos-com-hifen viram {slug}
    return p.netloc + caminho


_RASTREIO = re.compile(r"^(utm_\w+|fbclid|gclid|gad_source|mc_\w+|ref|origem)$", re.I)


def limpar_url(u: str) -> str:
    """Tira âncora e parâmetros de rastreamento (utm_*, fbclid…), que mudam o link sem mudar o lote."""
    u = u.split("#")[0]
    if "?" not in u:
        return u
    base_, q = u.split("?", 1)
    resto = [p for p in q.split("&") if p and not _RASTREIO.match(p.split("=", 1)[0])]
    return base_ + ("?" + "&".join(resto) if resto else "")


def links_de_lotes(doc: BeautifulSoup, base: str, minimo: int = 3) -> list[str]:
    hrefs = []
    for a in doc.find_all("a", href=True):
        u = limpar_url(urljoin(base, a["href"].strip()))
        if urlparse(u).netloc.replace("www.", "") != urlparse(base).netloc.replace("www.", ""):
            continue
        if _NAO_LOTE.search(u) or _PAGINACAO.search(u):
            continue
        if re.search(r"\d{2,}", urlparse(u).path):
            hrefs.append(u.split("#")[0])
    grupos = defaultdict(list)
    for u in hrefs:
        grupos[formato(u)].append(u)
    candidatos = [(f, us) for f, us in grupos.items() if len(set(us)) >= minimo]
    if not candidatos:
        return []
    # prefere formatos com cara de lote; depois o mais numeroso
    candidatos.sort(key=lambda x: (bool(_CARA_DE_LOTE.search(x[0])), len(set(x[1]))), reverse=True)
    vistos, out = set(), []
    for u in candidatos[0][1]:
        if u not in vistos:
            vistos.add(u)
            out.append(u)
    return out


def links_por_padrao(doc: BeautifulSoup, base: str, padrao: str) -> list[str]:
    rx = re.compile(padrao)
    out = []
    for a in doc.find_all("a", href=True):
        u = limpar_url(urljoin(base, a["href"].strip()))
        if rx.search(u) and u not in out:
            out.append(u)
    return out


def cartoes(doc: BeautifulSoup, base: str, lotes: list[str]) -> dict[str, Tag]:
    """Para cada URL de lote, o menor ancestral que contém só esse lote."""
    alvo = set(lotes)
    por_url: dict[str, Tag] = {}
    for a in doc.find_all("a", href=True):
        u = limpar_url(urljoin(base, a["href"].strip()))
        if u not in alvo or u in por_url:
            continue
        no = a
        while no.parent is not None and isinstance(no.parent, Tag) and no.parent.name not in ("body", "html"):
            urls_no_pai = {limpar_url(urljoin(base, x["href"])) for x in no.parent.find_all("a", href=True)} & alvo
            if len(urls_no_pai) > 1:
                break
            no = no.parent
        por_url[u] = no
    return por_url


def texto(no: Tag | BeautifulSoup) -> str:
    for s in no.find_all(["script", "style", "noscript", "svg"]):
        s.decompose()
    return re.sub(r"\n\s*\n+", "\n", no.get_text("\n", strip=True))


def proximas_paginas(doc: BeautifulSoup, base: str, atual: str) -> list[str]:
    out = []
    for a in doc.find_all("a", href=True):
        u = urljoin(base, a["href"])
        if _PAGINACAO.search(u) and u != atual and urlparse(u).netloc == urlparse(base).netloc:
            out.append(u)
    return list(dict.fromkeys(out))


def jsonld(doc: BeautifulSoup) -> list[dict]:
    itens = []
    for s in doc.find_all("script", type="application/ld+json"):
        try:
            d = json.loads(s.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        pilha = d if isinstance(d, list) else [d]
        while pilha:
            x = pilha.pop()
            if isinstance(x, dict):
                if "@graph" in x:
                    pilha.extend(x["@graph"])
                itens.append(x)
    return itens


def dados_jsonld(doc: BeautifulSoup) -> dict:
    """Campos de schema.org (Product/Offer/Event/Place/RealEstateListing) quando o site publica."""
    out: dict = {}
    for x in jsonld(doc):
        tipo = x.get("@type")
        tipos = tipo if isinstance(tipo, list) else [tipo]
        if any(t in ("Product", "Offer", "RealEstateListing", "Event", "Residence", "Place", "SingleFamilyResidence", "Apartment") for t in tipos):
            out.setdefault("titulo", x.get("name"))
            out.setdefault("descricao", x.get("description"))
            img = x.get("image")
            if img:
                out.setdefault("fotos", [i if isinstance(i, str) else i.get("url") for i in (img if isinstance(img, list) else [img])])
            ofe = x.get("offers") or (x if "price" in x else None)
            if isinstance(ofe, list):
                ofe = ofe[0] if ofe else None
            if isinstance(ofe, dict) and ofe.get("price"):
                try:
                    out.setdefault("lance", float(str(ofe["price"]).replace(",", ".")))
                except ValueError:
                    pass
            end = x.get("address") or (x.get("location") or {}).get("address") if isinstance(x.get("location"), dict) else x.get("address")
            if isinstance(end, dict):
                out.setdefault("endereco", end.get("streetAddress"))
                out.setdefault("cidade", end.get("addressLocality"))
                out.setdefault("uf", end.get("addressRegion"))
                out.setdefault("cep", end.get("postalCode"))
            if x.get("endDate"):
                out.setdefault("fim", x["endDate"])
    return {k: v for k, v in out.items() if v}


def fotos(doc: BeautifulSoup, base: str, limite: int = 12) -> list[str]:
    urls = []
    og = doc.find("meta", property="og:image")
    if og and og.get("content"):
        urls.append(urljoin(base, og["content"]))
    for img in doc.find_all("img"):
        src = img.get("data-src") or img.get("data-lazy") or img.get("src") or ""
        if not src or src.startswith("data:"):
            continue
        u = urljoin(base, src)
        if re.search(r"(logo|icon|banner|sprite|whatsapp|selo|bandeira|placeholder|avatar)", u, re.I):
            continue
        w = img.get("width")
        if w and str(w).isdigit() and int(w) < 120:
            continue
        urls.append(u)
    return list(dict.fromkeys(urls))[:limite]


def documentos(doc: BeautifulSoup, base: str) -> dict:
    out = {}
    for a in doc.find_all("a", href=True):
        rot = (a.get_text(" ", strip=True) + " " + a["href"]).lower()
        u = urljoin(base, a["href"])
        if "edital" in rot and "edital_url" not in out:
            out["edital_url"] = u
        elif "matr" in rot and ("pdf" in rot or "matr" in a.get_text().lower()) and "matricula_url" not in out:
            out["matricula_url"] = u
        elif "laudo" in rot and "laudo_url" not in out:
            out["laudo_url"] = u
    return out


def plataforma_por_rodape(doc: BeautifulSoup) -> str | None:
    t = doc.get_text(" ", strip=True)
    m = re.search(r"(?:desenvolvido|criado|plataforma|powered)\s+(?:por|by)\s*:?\s*([A-Za-zÀ-ú0-9 .&-]{3,40})", t, re.I)
    return m.group(1).strip() if m else None


def contar_formatos(urls: list[str]) -> Counter:
    return Counter(formato(u) for u in urls)
