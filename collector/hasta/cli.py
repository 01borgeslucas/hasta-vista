"""Linha de comando do coletor.

  python -m hasta fontes --planilha Leiloeiros.xlsx   monta sources/registry.csv
  python -m hasta validar [--limite 50]                visita os sites "a validar"
  python -m hasta coletar [--conector caixa] [--fontes a.com.br,b.com.br] [--shard 1/8]
  python -m hasta consolidar                           junta as coletas e gera web/data
  python -m hasta amostra                              gera web/data com a amostra real (prévia)
  python -m hasta relatorio                            resumo de cobertura em sources/cobertura.md
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from . import amostra, export, pipeline, registry, validar

RAIZ = Path(__file__).resolve().parents[2]
REG = RAIZ / "sources" / "registry.csv"
WEB = RAIZ / "web" / "data"
DADOS = RAIZ / "dados"

COLETAVEIS = {"ativo", "sem_lotes_agora", "a_coletar", "erro", "a_validar"}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="hasta", description="Coletor do Hasta Vista")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fontes"); f.add_argument("--planilha", type=Path)
    v = sub.add_parser("validar"); v.add_argument("--limite", type=int); v.add_argument("--todas", action="store_true")
    sub.add_parser("descobrir", help="procura sites de leiloeiros nas páginas de leilão dos tribunais")
    c = sub.add_parser("coletar")
    c.add_argument("--conector"); c.add_argument("--fontes"); c.add_argument("--shard", default="1/1")
    c.add_argument("--rotulo", default=None); c.add_argument("--limite", type=int)
    c.add_argument("--sem-br", action="store_true", help="pula fontes que exigem IP do Brasil")
    c.add_argument("--so-br", action="store_true", help="só fontes que exigem IP do Brasil")
    c.add_argument("--max-paginas", type=int, default=25); c.add_argument("--trabalhadores", type=int, default=8)
    c.add_argument("--prazo-min", type=float, default=None, help="tempo máximo da parte; fontes travadas são abandonadas")
    sub.add_parser("consolidar")
    sub.add_parser("amostra")
    sub.add_parser("relatorio")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s", datefmt="%H:%M:%S")

    if a.cmd == "fontes":
        reg = registry.montar(a.planilha)
        registry.salvar(reg, REG)
        print(f"{len(reg)} fontes em {REG}")
    elif a.cmd == "descobrir":
        novos = validar.descobrir_todas(REG)
        print(f"{len(novos)} sites novos de leiloeiros encontrados nos tribunais")
        for d, quem in sorted(novos.items()):
            print(f"  {d}  ({', '.join(quem)})")
    elif a.cmd == "validar":
        res = validar.validar(REG, RAIZ / "sources" / "validacao.csv", () if a.todas else ("a_validar",), a.limite)
        print(f"{len(res)} sites visitados; {sum(r['no_ar'] for r in res)} no ar")
        for nome, n in validar.agrupar_plataformas(RAIZ / "sources" / "validacao.csv")[:15]:
            print(f"  {n:4d}  {nome}")
    elif a.cmd == "coletar":
        fontes = [x for x in registry.carregar(REG) if x["status"] in COLETAVEIS and x["tipo"] != "outro"]
        if a.fontes:
            sel = set(a.fontes.split(","))
            fontes = [x for x in registry.carregar(REG) if x["dominio"] in sel]
        if a.conector:
            fontes = [x for x in fontes if (pipeline.perfil(x["dominio"]).get("conector") or x["conector"]) == a.conector]
        if a.sem_br:
            fontes = [x for x in fontes if not x["requer_ip_br"]]
        if a.so_br:
            fontes = [x for x in fontes if x["requer_ip_br"]]
        i, n = map(int, a.shard.split("/"))
        fontes = [x for k, x in enumerate(sorted(fontes, key=lambda x: x["dominio"])) if k % n == i - 1][: a.limite or None]
        r = pipeline.coletar(fontes, DADOS / "parciais", a.rotulo or f"parte-{i}-de-{n}", trabalhadores=a.trabalhadores,
                             max_paginas=a.max_paginas, prazo_min=a.prazo_min)
        print(r)
        if a.prazo_min:
            sys.stdout.flush()
            os._exit(0)  # não espera fontes travadas (threads presas no navegador ou na rede)
    elif a.cmd == "consolidar":
        st = pipeline.consolidar(DADOS / "parciais", DADOS / "estado.json.gz", WEB, REG)
        print({k: v for k, v in st.items() if not k.startswith("por_")})
    elif a.cmd == "amostra":
        fx = RAIZ / "collector" / "tests" / "fixtures"
        lotes = amostra.carregar(fx / "amostra_bruta.txt")
        import json
        from datetime import datetime
        from .connectors.superbid import lote_da_oferta
        from .util import BRT
        for o in json.loads((fx / "superbid_ofertas.json").read_text(encoding="utf-8"))["offers"]:
            if (l := lote_da_oferta(o)):
                l.incluido_em = l.visto_em = datetime(2026, 12, 18, 12, 0, tzinfo=BRT)
                lotes.append(l)
        from .connectors.leilojus import ler_agenda, lotes_de_cartao
        for c in ler_agenda((fx / "leilojus_amostra.html").read_text(encoding="utf-8")):
            for l in lotes_de_cartao(c):
                l.incluido_em = l.visto_em = datetime(2026, 12, 18, 12, 0, tzinfo=BRT)
                lotes.append(l)
        reg = registry.carregar(REG)
        marcas = dict(l[3:].strip().split("|", 1) for l in (fx / "amostra_bruta.txt").read_text(encoding="utf-8").splitlines() if l.startswith("## "))
        marcas["superbid.net"] = "Superbid"
        marcas["leilojus.tjdft.jus.br"] = "TJDFT – LeiloJus"
        st = export.exportar(lotes, reg, WEB, amostra=True, marcas=marcas)
        export.exportar_fontes(reg, WEB)
        print({k: v for k, v in st.items() if not k.startswith("por_")})
    elif a.cmd == "relatorio":
        escrever_relatorio()


def escrever_relatorio():
    from collections import Counter
    reg = registry.carregar(REG)
    pl = [r for r in reg if "planilha" in r["origem"]]
    novos = [r for r in pl if not r["no_leilaoaqui"] and r["tipo"] == "leiloeiro"]
    linhas = [
        "# Cobertura de fontes do Hasta Vista", "",
        f"- Fontes no registro: **{len(reg)}**",
        f"- Sites da planilha (2 abas): **{len(pl)}**; já entre as fontes do Leilão Aqui: **{sum(r['no_leilaoaqui'] for r in pl)}**; "
        f"novos: **{len(pl) - sum(r['no_leilaoaqui'] for r in pl)}** (dos quais {len(novos)} com cara de site de leilão).",
        f"- Sites do Leilão Aqui fora da planilha (acrescentados): **{sum(1 for r in reg if r['origem'] == 'leilaoaqui')}**",
        f"- Curadoria (bancos, governo, tribunais, plataformas): **{sum('curadoria' in r['origem'] for r in reg)}**", "",
        "## Situação", "", *[f"- {k}: {v}" for k, v in Counter(r["status"] for r in reg).most_common()], "",
        "## Novos sites de leiloeiros por UF (da planilha, fora do Leilão Aqui)", "",
        *[f"- {uf}: {n}" for uf, n in sorted(Counter(u for r in novos for u in (r['ufs'] or '').split(',') if u).items())], "",
        "## Possíveis erros de digitação na planilha", "",
        *[f"- {r['dominio']} ({r['leiloeiros'][:60]})" for r in reg if "digitação" in (r.get("notas") or "")],
    ]
    arq = RAIZ / "sources" / "cobertura.md"
    arq.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print(f"Relatório em {arq}")


if __name__ == "__main__":
    sys.exit(main())
