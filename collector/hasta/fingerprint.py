"""Reconhece a plataforma (sistema) por trás de um site de leiloeiro.

Muitos leiloeiros usam o mesmo sistema "de prateleira". Saber qual é permite usar um único
conector para dezenas de sites. As regras abaixo vêm do que já se observou nos sites; o
validador semanal registra também o texto "Desenvolvido por …" de cada site para que novas
plataformas apareçam no relatório de agrupamentos.
"""
from __future__ import annotations

import re

REGRAS = [
    # (id, nome, padrões no HTML)
    ("superbid_exchange", "Superbid Exchange (white-label)", [r"Superbid Exchange", r"offer-query\.superbid", r"sbwebservices", r"s4bdigital"]),
    ("leiloesjudiciais", "Plataforma Leilões Judiciais", [r"leiloesjudiciais\.com\.br", r"0800[\s-]?707[\s-]?9272"]),
    ("soleon", "Soleon", [r"soleon", r"Soleon Tecnologia"]),
    ("suaplataformadeleilao", "Sua Plataforma de Leilão", [r"suaplataformadeleilao", r"Sua Plataforma de Leil"]),
    ("yii_lotes", "Plataforma Yii (Mega Leilões / Grupo Lance)", [r"Exibindo\s+\d+\s*-\s*\d+\s+de\s+[\d.]+\s+itens", r"[?&]per-page=\d+"]),
    ("bomvalor", "Bomvalor", [r"bomvalor"]),
    ("leilao_br_sistemas", "Leilão BR / LeiloesBR", [r"leiloesbr\.com\.br", r"LeilõesBR"]),
    ("e_leiloes", "e-Leilões", [r"e-leiloes\.com\.br"]),
    ("wordpress", "WordPress (site institucional)", [r"wp-content/", r"<meta name=\"generator\" content=\"WordPress"]),
    ("wix", "Wix (site institucional)", [r"static\.wixstatic\.com", r"wix\.com Website Builder"]),
    ("spa_js", "Site só em JavaScript", [r"<div id=\"(root|app|__next)\"></div>", r"<app-root"]),
]
_COMP = [(i, n, [re.compile(p, re.I) for p in ps]) for i, n, ps in REGRAS]


def detectar(html: str) -> dict:
    achados = []
    for i, n, ps in _COMP:
        ev = [p.pattern for p in ps if p.search(html or "")]
        if ev:
            achados.append({"id": i, "nome": n, "evidencias": ev})
    prioridade = [r[0] for r in REGRAS]
    achados.sort(key=lambda a: prioridade.index(a["id"]))
    tem_imoveis = bool(re.search(r"im[óo]ve(l|is)|apartamento|terreno|casa\b", html or "", re.I))
    tem_leilao = bool(re.search(r"leil[ãa]o|pra[çc]a|lance|arremat", html or "", re.I))
    return {"plataforma": achados[0]["id"] if achados else None, "todas": achados,
            "parece_leilao": tem_leilao, "fala_de_imoveis": tem_imoveis}
