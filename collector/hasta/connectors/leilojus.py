"""LeiloJus, a agenda oficial de leilões do TJDFT (https://leilojus.tjdft.jus.br/agenda).

O site é feito em JavaScript: abrimos cada página da agenda no navegador e lemos os
cartões (um por processo). Cada bem da tabela "Bens" vira um lote. Guardamos o número
do processo, a vara, o leiloeiro e as datas das hastas; os nomes das partes não são
guardados (LGPD)."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Iterator
from urllib.parse import quote

from ..enrich import finalizar
from ..extract.paginas import sopa
from ..models import Lote, Praca
from ..util import BRT, agora, dinheiro, id_curto
from .base import Conector

BASE = "https://leilojus.tjdft.jus.br"
AGENDA = BASE + "/agenda?filtro={filtro}&page={pagina}&size=30&sort=id,desc"

_IMOVEL = re.compile(
    r"\b(im[óo]ve(l|is)|apartamento|apto|casa|sobrado|terreno|lotes?\b\s*(n|\d)|lote\s+\d|gleba|ch[áa]cara|s[íi]tio|fazenda|"
    r"sala|loja|galp[ãa]o|pr[ée]dio|edif[íi]cio|kitnet|quitinete|box|garagem|matr[íi]cula|[áa]rea\s+(especial|total|privativa)|"
    r"fra[çc][ãa]o\s+ideal|direitos\s+aquisitivos|unidade\s+aut[ôo]noma|\bQ[NSI][A-Z]{0,2}\s*\d|\bSQ[NS]|\bSHI[NS]|\bSCL|\bSMPW|\bSHIS)",
    re.I)
_NAO_IMOVEL = re.compile(r"\b(ve[íi]culo|placa|renavam|motocicleta|autom[óo]vel|caminh[ãa]o|trator|reboque|semirreboque)\b", re.I)
_HASTA = re.compile(r"(\d)\s*ª\s*Hasta\s*\(?\s*(\d{2}/\d{2}/\d{4})\s*(\d{1,2}:\d{2})?", re.I)
_FORA = re.compile(r"arrematad|cancelad|suspens|retirad|adjudicad|acordo|remi[çc][ãa]o|sustad", re.I)


def e_imovel(descricao: str, marcado_imovel: bool) -> bool:
    if _NAO_IMOVEL.search(descricao) and not re.search(r"im[óo]vel|apartamento|terreno|casa", descricao, re.I):
        return False
    return bool(_IMOVEL.search(descricao)) or marcado_imovel and not _NAO_IMOVEL.search(descricao)


def _data(dmy: str, hm: str | None) -> datetime | None:
    try:
        d = datetime.strptime(f"{dmy} {hm or '12:00'}", "%d/%m/%Y %H:%M")
        return d.replace(tzinfo=BRT)
    except ValueError:
        return None


def ler_agenda(html: str) -> list[dict]:
    """Lê os cartões de processo da agenda já renderizada."""
    doc = sopa(html)
    vistos, saida = set(), []
    for cab in doc.find_all(["h3", "h4", "h5", "h6"]):
        if not cab.get_text(" ", strip=True).startswith("Processo:"):
            continue
        card = cab
        for _ in range(8):
            card = card.parent
            if card is None or card.find("table"):
                break
        if card is None or not card.find("table") or id(card) in vistos:
            continue
        vistos.add(id(card))
        txt = card.get_text("\n", strip=True)
        linhas = [l.strip() for l in txt.split("\n") if l.strip()]
        m = re.search(r"Processo:\s*([\d.\-]+)", txt)
        processo = m.group(1) if m else None
        vara = (re.search(r"Vara:\s*(.+)", txt) or [None, None])[1]
        leiloeiro = (re.search(r"Leiloeiro:\s*(.+)", txt) or [None, None])[1]
        marcado_imovel = "Imóvel" in linhas
        forma = next((l for l in linhas if l in ("Eletrônico", "Presencial", "Simultâneo")), None)
        local, edital = None, None
        for a in card.find_all("a", href=True):
            rotulo = a.get_text(" ", strip=True).lower()
            if "edital" in rotulo and not edital:
                edital = a["href"]
            elif a["href"].startswith("http") and not local and "tjdft.jus.br" not in a["href"]:
                local = a["href"]
        tabela = card.find("table")
        datas = {}
        for th in tabela.find_all(["th", "td"]):
            for n, dmy, hm in _HASTA.findall(th.get_text(" ", strip=True)):
                datas.setdefault(int(n), _data(dmy, hm))
        bens = []
        for tr in tabela.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) < 3:
                continue
            desc = tds[1].get_text(" ", strip=True)
            if not desc or desc.lower().startswith("totais"):
                continue
            status = " ".join(td.get_text(" ", strip=True) for td in tds[3:])
            bens.append({"n": tds[0].get_text(strip=True).rstrip("."), "descricao": desc,
                         "avaliacao": dinheiro(tds[2].get_text(" ", strip=True)), "status": status})
        saida.append({"processo": processo, "vara": vara, "leiloeiro": leiloeiro, "imovel": marcado_imovel,
                      "forma": forma, "local": local, "edital": edital, "datas": datas, "bens": bens})
    return saida


def _cidade_uf(desc: str) -> tuple[str | None, str | None]:
    m = re.search(r"((?:[A-ZÀ-Ú][\wÀ-ú'’.]*\s?){1,4})\s*[/-]\s*(DF|GO|MG|BA|TO|MT|MS|SP|RJ)\b", desc)
    if m:
        return m.group(1).strip(" .,-"), m.group(2)
    return None, "DF"


def lotes_de_cartao(c: dict, fonte: str = "leilojus.tjdft.jus.br") -> Iterator[Lote]:
    hoje = agora()
    for b in c["bens"]:
        if _FORA.search(b["status"] or "") or not e_imovel(b["descricao"], c["imovel"]):
            continue
        cidade, uf = _cidade_uf(b["descricao"])
        pracas = [Praca(n, d, b["avaliacao"] if n == 1 else None) for n, d in sorted(c["datas"].items())]
        if pracas and all(p.data and p.data < hoje for p in pracas):
            continue
        url = AGENDA.format(filtro=quote(c["processo"] or ""), pagina=1)
        titulo = re.sub(r"^(UM|UMA)\s+IM[ÓO]VEL\s+(localizado|situado)\s+(em|na|no)\s+", "", b["descricao"], flags=re.I)
        l = Lote(fonte=fonte, url=url, titulo=titulo[:160], uf=uf, cidade=cidade, pracas=pracas,
                 avaliacao=b["avaliacao"], modalidade="Judicial", processo=c["processo"],
                 leiloeiro=(c["leiloeiro"] or "").title() or None, comitente="TJDFT", descricao=b["descricao"],
                 edital_url=c["edital"], id_origem=id_curto(c["processo"] or "", b["n"], b["descricao"][:60]))
        l.extras.update({"vara": c["vara"], "site_do_leilao": c["local"], "forma": c["forma"], "tribunal": "TJDFT"})
        yield finalizar(l, None, "Judicial")


class LeiloJus(Conector):
    nome = "leilojus"

    def coletar(self) -> Iterator[Lote]:
        maximo = int(self.perfil.get("max_paginas", 40))
        sem_futuro = 0
        for pagina in range(1, maximo + 1):
            if self.tempo_esgotado():
                break
            url = AGENDA.format(filtro="", pagina=pagina)
            cap = self.http.capturar(url, esperar_ms=int(self.perfil.get("esperar_ms", 3500)))
            cartoes = ler_agenda(cap["html"])
            if not cartoes:
                if pagina == 1:
                    self.avisar("agenda sem cartões (página mudou?) APIs vistas: "
                                + ", ".join(j["url"] for j in cap["jsons"][:5]))
                break
            lotes = [l for c in cartoes for l in lotes_de_cartao(c, self.dominio)]
            yield from lotes
            futuras = [d for c in cartoes for d in c["datas"].values() if d and d >= agora()]
            sem_futuro = 0 if futuras else sem_futuro + 1
            if sem_futuro >= 2:
                break
