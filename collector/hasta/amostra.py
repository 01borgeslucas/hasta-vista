"""Carrega a amostra real (tests/fixtures/amostra_bruta.txt) pelo mesmo caminho dos conectores.

Também serve de modelo para "feeds" simples enviados por leiloeiros em texto separado por |.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .enrich import finalizar
from .models import Lote, Praca
from .util import BRT, area_m2, data_hora, dinheiro, inteiro

COLUNAS = ["tipo", "titulo", "cidade", "uf", "bairro", "area", "quartos", "valor_1", "data_1",
           "valor_2", "data_2", "avaliacao", "modalidade", "comitente", "ocupacao", "url"]


def carregar(arq: Path, visto_em: datetime | None = None) -> list[Lote]:
    lotes, fonte = [], None
    visto_em = visto_em or datetime(2026, 12, 18, 12, 0, tzinfo=BRT)
    for bruta in arq.read_text(encoding="utf-8").splitlines():
        if bruta.startswith("## "):
            fonte = bruta[3:].split("|")[0].strip()
            continue
        if not bruta.strip() or bruta.startswith("#"):
            continue
        r = dict(zip(COLUNAS, [c.strip() for c in bruta.split("|")]))
        pracas = []
        for n in (1, 2):
            v, d = dinheiro(r[f"valor_{n}"]), data_hora(r[f"data_{n}"])
            if v or d:
                pracas.append(Praca(numero=n, data=d, valor=v))
        if len(pracas) == 1 and not r["valor_2"]:
            pracas[0].numero = 1 if r["data_1"] else 0
        lote = Lote(
            fonte=fonte, url=r["url"], titulo=r["titulo"], tipo=r["tipo"], uf=r["uf"] or None,
            cidade=r["cidade"] or None, bairro=r["bairro"] or None,
            area_privativa=area_m2(r["area"]) if r["area"] else None, quartos=inteiro(r["quartos"]),
            pracas=pracas, avaliacao=dinheiro(r["avaliacao"]), comitente=r["comitente"] or None,
            ocupacao=r["ocupacao"] or "Não informado", visto_em=visto_em, incluido_em=visto_em,
        )
        if lote.tipo in ("Terreno", "Rural", "Gleba") and lote.area_privativa:
            lote.area_terreno, lote.area_privativa = lote.area_privativa, None
        # Endereço: nas fontes que mostram a rua no título (ex.: Portal Zuk)
        if fonte == "portalzuk.com.br":
            lote.endereco = lote.titulo
            lote.titulo = f"{r['tipo']} – {r['bairro']}, {r['cidade']}/{r['uf']}"
        finalizar(lote, categoria=r["tipo"], modalidade_txt=r["modalidade"])
        lotes.append(lote)
    return lotes
