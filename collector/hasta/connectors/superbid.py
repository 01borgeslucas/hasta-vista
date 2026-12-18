"""Superbid / Superbid Exchange — API pública de ofertas (a mesma que o site usa).

GET https://offer-query.superbid.net/offers/?portalId=2&pageNumber=1&pageSize=50
    &locale=pt_BR&searchType=opened&filter=product.productType.description:imoveis
Resposta: {"total": N, "offers": [...]} — cada oferta traz preço, encerramento, fotos,
anexos (edital/matrícula), endereço, coordenadas e características do imóvel.
Página do lote: https://www.superbid.net/oferta/{id}

O portal 2 é o marketplace superbid.net, que reúne muitos comitentes e leiloeiros que usam o
Superbid Exchange. Sites white-label com portal próprio podem ser configurados no perfil
(sources/perfis/<dominio>.json → {"conector": "superbid", "portal_id": N, "url_lote": "..."}).
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Iterator

from ..enrich import finalizar
from ..models import Lote, Praca
from ..util import BRT, area_m2, chave, dinheiro, inteiro, uf_de
from .base import Conector

API = "https://offer-query.superbid.net/offers/"


def _props(oferta: dict) -> dict:
    out = {}
    for g in ((oferta.get("product") or {}).get("template") or {}).get("groups") or []:
        for p in g.get("properties") or []:
            if p.get("id") and p.get("value") not in (None, ""):
                out[p["id"].lower()] = p["value"]
    return out


def _data(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=BRT)
    except ValueError:
        return None


def _modalidade(o: dict) -> str | None:
    a = o.get("auction") or {}
    sub = " ".join(s.get("subMarketplaceDesc", "") for s in a.get("subMarketplaces") or [])
    txt = chave(f"{a.get('modalityDesc', '')} {sub} {a.get('judicialPracaDescription', '')}")
    if a.get("judicialPraca") or "judicial" in txt and "extrajudicial" not in txt or a.get("judicialControlNumber"):
        return "Judicial"
    if "extrajudicial" in txt or "alienacao fiduciaria" in txt:
        return "Extrajudicial"
    if "tomada de preco" in txt or "venda direta" in txt or "proposta" in txt:
        return "Venda direta"
    return None


def lote_da_oferta(o: dict, fonte: str = "superbid.net", url_lote: str = "https://www.superbid.net/oferta/{id}") -> Lote | None:
    prod = o.get("product") or {}
    if chave((prod.get("productType") or {}).get("description", "")) not in ("imoveis", "imovel", ""):
        return None
    props = _props(o)
    loc = prod.get("location") or {}
    cidade, uf = None, None
    if m := re.match(r"\s*(.+?)\s*-\s*([A-Z]{2})\s*$", loc.get("city") or ""):
        cidade, uf = m.group(1), m.group(2)
    else:
        uf = uf_de(loc.get("state"))
        cidade = loc.get("city")
    cat = (prod.get("subCategory") or {})
    categoria = f"{(cat.get('category') or {}).get('description', '')} {cat.get('description', '')}"
    a = o.get("auction") or {}
    praca_txt = chave(a.get("judicialPracaDescription") or "")
    n = 2 if "2" in praca_txt else 1 if "1" in praca_txt else 0
    preco = o.get("price") or (o.get("offerDetail") or {}).get("reservedPrice")
    titulo = re.sub(r"<[^>]+>", " ", prod.get("shortDesc") or "").strip()
    desc = re.sub(r"<br\s*/?>", "\n", prod.get("detailedDescription") or "")
    desc = re.sub(r"<[^>]+>", " ", desc)
    anexos = prod.get("attachments") or []
    edital = next((x["link"] for x in anexos if re.search(r"edital", x.get("originalFileName", ""), re.I)), None)
    matric = next((x["link"] for x in anexos if re.search(r"matr", x.get("originalFileName", ""), re.I)), None)
    geo = loc.get("locationGeo") or {}
    situacao = chave(str(props.get("situacao", "")))
    l = Lote(
        fonte=fonte, url=url_lote.format(id=o["id"]), titulo=titulo, tipo=categoria, uf=uf, cidade=cidade,
        endereco=props.get("endereco") or None,
        area_privativa=area_m2(props.get("areaprivativa") or props.get("areautil")) if (props.get("areaprivativa") or props.get("areautil")) else None,
        area_total=area_m2(props.get("areatotal")) if props.get("areatotal") else None,
        area_terreno=area_m2(props.get("areadoterreno")) if props.get("areadoterreno") else None,
        quartos=inteiro(props.get("dormitorios") or props.get("quartos")), vagas=inteiro(props.get("vagas") or props.get("vagasdegaragem")),
        pracas=[Praca(n, _data(o.get("endDate")), float(preco) if preco else None)],
        comitente=(o.get("seller") or {}).get("name") or (o.get("store") or {}).get("name"),
        leiloeiro=(a.get("auctioneer") or {}).get("name") if isinstance(a.get("auctioneer"), dict) else a.get("auctioneer"),
        processo=a.get("judicialControlNumber"), matricula=str(props.get("matricula")) if props.get("matricula") else None,
        ocupacao="Desocupado" if "desocupad" in situacao else "Ocupado" if "ocupad" in situacao else "Não informado",
        fotos=[g["link"] for g in prod.get("galleryJson") or [] if g.get("link")][:12],
        edital_url=edital, matricula_url=matric, descricao=desc[:4000], id_origem=f"superbid_{o['id']}",
    )
    if geo.get("lat") and loc.get("displayOnMap"):
        l.lat, l.lng, l.geo_precisao = geo["lat"], geo["lon"], "endereco"
    if (o.get("installmentPaymentTerms") or {}) or (o.get("commercialCondition") or {}).get("maxInstallments"):
        l.aceita_parcelamento = True
    l.extras["comissao_pct"] = (o.get("groupOffer") or {}).get("commissionPercent")
    l.extras["lances"] = o.get("totalBids")
    finalizar(l, categoria=categoria, modalidade_txt=None)
    l.modalidade = _modalidade(o) or l.modalidade
    return l


class Superbid(Conector):
    nome = "superbid"

    def coletar(self) -> Iterator[Lote]:
        portal = self.perfil.get("portal_id", 2)
        url_lote = self.perfil.get("url_lote", "https://www.superbid.net/oferta/{id}")
        tam = 50
        pagina, vistos = 1, 0
        while True:
            dados = self.http.get(API, params={
                "portalId": portal, "pageNumber": pagina, "pageSize": tam, "locale": "pt_BR",
                "timeZoneId": "America/Sao_Paulo", "searchType": "opened",
                "filter": "product.productType.description:imoveis", "orderBy": "endDate:asc",
            }, json_=True)
            ofertas = dados.get("offers") or []
            for o in ofertas:
                l = lote_da_oferta(o, self.dominio, url_lote)
                if l:
                    yield l
            vistos += len(ofertas)
            if not ofertas or vistos >= (dados.get("total") or 0) or pagina >= self.opcoes.get("max_paginas", 200):
                break
            pagina += 1
        self.avisar(f"{vistos} ofertas lidas de {dados.get('total')} no portal {portal}")
