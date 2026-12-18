"""Junta o mesmo imóvel anunciado em mais de uma fonte.

Ex.: um imóvel da Caixa em "Leilão SFI" aparece na lista da Caixa e no site do leiloeiro;
um imóvel do Bradesco aparece na vitrine do banco e no site da Zuk. Mantemos um só cartão,
com o link de onde se dá o lance como principal e os outros em extras["tambem_em"].
"""
from __future__ import annotations

import re
from collections import defaultdict

from .models import Lote
from .util import chave

_CAIXA_ID = re.compile(r"(?<!\d)((?:1444|1555|8444|8555|8787|1000|1001)\d{9})(?!\d)")
# Fontes que são vitrines (o lance acontece em outro site): perdem para o site do leiloeiro.
VITRINES = {"banco.bradesco", "itau.com.br", "seuimovelbb.com.br"}


def _rua_num(endereco: str | None) -> str | None:
    if not endereco:
        return None
    c = chave(endereco)
    m = re.search(r"^(.*?\D)\s(\d{1,6})\b", c)
    if not m:
        return None
    rua = re.sub(r"^(r|rua|av|avenida|al|alameda|trav|travessa|estr|estrada|rod|rodovia|pc|praca)\s", "", m.group(1)).strip()
    return f"{rua}#{m.group(2)}"


def chaves(l: Lote) -> list[str]:
    ks = []
    texto = " ".join(filter(None, [l.titulo, l.descricao, l.id_origem]))
    for cid in set(_CAIXA_ID.findall(texto)):
        ks.append(f"caixa:{cid}")
    if l.processo and l.matricula:
        ks.append(f"proc:{l.processo}:{l.matricula}")
    if (rn := _rua_num(l.endereco)) and l.uf and l.cidade:
        compl = re.search(r"\b(apto|apartamento|ap|sala|lote|casa|unidade|un)\s*\.?\s*(\w+)", chave(l.endereco or ""))
        ks.append(f"end:{l.uf}:{chave(l.cidade)}:{rn}:{compl.group(2) if compl else ''}")
    return ks


def _pontos(l: Lote) -> int:
    return sum(1 for v in (l.endereco, l.bairro, l.area_privativa or l.area_total or l.area_terreno, l.quartos,
                           l.avaliacao, l.fotos, l.edital_url, l.matricula_url, l.processo) if v)


def deduplicar(lotes: list[Lote]) -> list[Lote]:
    pai = list(range(len(lotes)))

    def raiz(i):
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i

    por_chave = defaultdict(list)
    for i, l in enumerate(lotes):
        for k in chaves(l):
            por_chave[k].append(i)
    for idx in por_chave.values():
        for j in idx[1:]:
            a, b = raiz(idx[0]), raiz(j)
            if a != b and lotes[idx[0]].fonte != lotes[j].fonte:
                pai[b] = a
    grupos = defaultdict(list)
    for i in range(len(lotes)):
        grupos[raiz(i)].append(lotes[i])
    saida = []
    for g in grupos.values():
        if len(g) == 1:
            saida.append(g[0])
            continue
        g.sort(key=lambda l: (l.fonte in VITRINES, l.fonte == "venda-imoveis.caixa.gov.br" and any(
            x.fonte != l.fonte for x in g), -_pontos(l)))
        principal = g[0]
        for outro in g[1:]:
            for campo in ("endereco", "bairro", "area_privativa", "area_total", "area_terreno", "quartos", "vagas",
                          "avaliacao", "edital_url", "matricula_url", "processo", "matricula", "comitente", "banco",
                          "aceita_fgts", "aceita_financiamento", "aceita_parcelamento", "divida_iptu", "divida_condominio"):
                if getattr(principal, campo) in (None, "", []) and getattr(outro, campo) not in (None, "", []):
                    setattr(principal, campo, getattr(outro, campo))
            if not principal.fotos and outro.fotos:
                principal.fotos = outro.fotos
            if principal.lat is None or (principal.geo_precisao != "endereco" and outro.geo_precisao == "endereco"):
                principal.lat, principal.lng, principal.geo_precisao = outro.lat, outro.lng, outro.geo_precisao
            principal.extras.setdefault("tambem_em", []).append({"fonte": outro.fonte, "url": outro.url})
        saida.append(principal)
    return saida
