"""Caixa Econômica Federal — lista oficial de imóveis à venda por UF (CSV) + página de detalhe.

- Lista: https://venda-imoveis.caixa.gov.br/listaweb/Lista_imoveis_{UF}.csv (separador ;, latin-1).
- Detalhe: https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel={id}
- Matrícula: https://venda-imoveis.caixa.gov.br/editais/matricula/{UF}/{id}.pdf
- O site da Caixa recusa acessos de fora do Brasil (403). Rode este conector numa máquina
  com IP brasileiro (runner "brasil" do GitHub Actions) ou defina HV_PROXY_BR.
"""
from __future__ import annotations

import csv
import io
import re
from typing import Iterator

from ..enrich import finalizar
from ..extract import paginas
from ..models import Lote, Praca
from ..util import UFS, agora, chave, dinheiro, data_hora
from .base import Conector

BASE = "https://venda-imoveis.caixa.gov.br"

MODALIDADES = [
    (r"venda direta online", "Venda direta online"),
    (r"venda online", "Venda online"),
    (r"licita", "Licitação aberta"),
    (r"sfi|leil", "Leilão SFI"),
    (r"venda direta|compra direta", "Venda direta"),
]


def modalidade(txt: str) -> str | None:
    c = chave(txt)
    for p, m in MODALIDADES:
        if re.search(p, c):
            return m
    return None


def regra_divida(txt: str) -> str | None:
    c = chave(txt)
    if not c:
        return None
    if "superior a 10" in c and "caixa paga" in c or "caixa paga integralmente" in c:
        return "caixa_acima_10"
    if "ate o limite de 10" in c or "exceder o limite de 10" in c:
        return "arrematante_ate_10"
    if "responsabilidade da caixa" in c or "caixa realizara o pagamento" in c:
        return "caixa"
    if "responsabilidade do comprador" in c or "responsabilidade do arrematante" in c:
        return "arrematante"
    return None


def ler_csv(conteudo: bytes, uf: str) -> list[dict]:
    texto = conteudo.decode("latin-1")
    linhas = texto.splitlines()
    # o cabeçalho é a primeira linha que começa com "N°"/"Nº"
    ini = next((i for i, l in enumerate(linhas) if re.match(r"\s*N[°º.]?\s*do im[óo]vel", l, re.I)), None)
    if ini is None:
        return []
    leitor = csv.reader(io.StringIO("\n".join(linhas[ini:])), delimiter=";")
    cab = [chave(c) for c in next(leitor)]
    regs = []
    for r in leitor:
        if not r or not r[0].strip():
            continue
        d = dict(zip(cab, [c.strip() for c in r]))
        d["_uf"] = uf
        regs.append(d)
    return regs


_RE_DESC = {
    "area_total": r"([\d.]+(?:,\d+)?|\d+\.\d+) de [áa]rea total",
    "area_privativa": r"([\d.]+(?:,\d+)?|\d+\.\d+) de [áa]rea privativa",
    "area_terreno": r"([\d.]+(?:,\d+)?|\d+\.\d+) de [áa]rea do terreno",
}


def _num(s: str) -> float | None:
    s = s.strip()
    if re.fullmatch(r"\d+\.\d+", s):  # a Caixa usa ponto decimal na descrição ("56.91")
        v = float(s)
    else:
        v = dinheiro(s)
    return v or None


def lote_do_csv(d: dict) -> Lote:
    g = lambda *ks: next((d[k] for k in ks if d.get(k)), "")
    num = re.sub(r"\D", "", g("n do imovel", "no do imovel", "n do imovel "))
    desc = g("descricao")
    uf = (d.get("uf") or d["_uf"]).strip().upper()
    l = Lote(
        fonte="venda-imoveis.caixa.gov.br",
        url=g("link de acesso") or f"{BASE}/sistema/detalhe-imovel.asp?hdnimovel={num}",
        titulo=(desc.split(",")[0] if desc else "Imóvel") + (f" – {g('bairro').title()}" if g("bairro") else ""),
        uf=uf, cidade=g("cidade").title(), bairro=g("bairro").title() or None, endereco=g("endereco") or None,
        avaliacao=dinheiro(g("valor de avaliacao")), comitente="Caixa Econômica Federal", banco="Caixa",
        descricao=desc, id_origem=f"caixa_{num}",
        fotos=[f"{BASE}/fotos/F{num}21.jpg"], matricula_url=f"{BASE}/editais/matricula/{uf}/{num}.pdf",
        incluido_em=agora(),
    )
    for campo, rx in _RE_DESC.items():
        if m := re.search(rx, desc, re.I):
            setattr(l, campo, _num(m.group(1)))
    if m := re.search(r"(\d+)\s*qto", desc, re.I):
        l.quartos = int(m.group(1))
    if m := re.search(r"(\d+)\s*vaga", desc, re.I):
        l.vagas = int(m.group(1))
    preco = dinheiro(g("preco", "valor de venda"))
    l.pracas = [Praca(numero=0, data=None, valor=preco)]
    l.modalidade = modalidade(g("modalidade de venda"))
    fin = g("financiamento")
    if fin:
        l.aceita_financiamento = fin.strip().lower().startswith("s")
    return l


def completar_com_detalhe(l: Lote, html: str) -> Lote:
    doc = paginas.sopa(html)
    t = paginas.texto(doc)
    tc = chave(t)
    if "fgts" in tc:
        l.aceita_fgts = not bool(re.search(r"nao (aceita|permite) (utilizacao do )?fgts", tc))
    if re.search(r"financiamento habitacional|aceita financiamento|permite financiamento", tc):
        l.aceita_financiamento = True
    elif re.search(r"nao aceita financiamento|somente a vista|pagamento a vista", tc):
        l.aceita_financiamento = l.aceita_financiamento or False
    if re.search(r"parcelamento", tc):
        l.aceita_parcelamento = True
    if m := re.search(r"tributos?\s*:?\s*(.{10,260}?)(?:condom[íi]nio|$)", t, re.I | re.S):
        l.divida_iptu = regra_divida(m.group(1))
    if m := re.search(r"condom[íi]nio\s*:?\s*(.{10,260}?)(?:\n\n|tributo|$)", t, re.I | re.S):
        l.divida_condominio = regra_divida(m.group(1))
    if m := re.search(r"data (?:do|da) (?:leil[ãa]o|licita[çc][ãa]o|encerramento)[^\d]{0,30}(\d{2}/\d{2}/\d{4}[^\n]{0,15})", t, re.I):
        if (dt := data_hora(m.group(1))) and l.pracas:
            l.pracas[0].data = dt
    if m := re.search(r"1[ºo°]\s*leil[ãa]o[^\d]{0,20}(\d{2}/\d{2}/\d{4}[^\n]{0,15}).{0,80}?R\$\s*([\d.,]+)", t, re.I | re.S):
        l.pracas = [Praca(1, data_hora(m.group(1)), dinheiro(m.group(2)))]
        if m2 := re.search(r"2[ºo°]\s*leil[ãa]o[^\d]{0,20}(\d{2}/\d{2}/\d{4}[^\n]{0,15}).{0,80}?R\$\s*([\d.,]+)", t, re.I | re.S):
            l.pracas.append(Praca(2, data_hora(m2.group(1)), dinheiro(m2.group(2))))
    if re.search(r"im[óo]vel em disputa|possui proposta", tc):
        l.extras["em_disputa"] = True
    if m := re.search(r"matr[íi]cula\(?s?\)?\s*:?\s*([\d.]+)", t, re.I):
        l.matricula = m.group(1).replace(".", "")
    if re.search(r"\bdesocupado\b", tc):
        l.ocupacao = "Desocupado"
    elif re.search(r"\bocupado\b", tc):
        l.ocupacao = "Ocupado"
    if not l.edital_url:
        docs = paginas.documentos(doc, l.url)
        l.edital_url = docs.get("edital_url")
    return l


class Caixa(Conector):
    nome = "caixa"
    requer_ip_br = True

    def coletar(self) -> Iterator[Lote]:
        ufs = self.opcoes.get("ufs") or list(UFS)
        conhecidos = self.opcoes.get("conhecidos") or set()
        hoje = agora().weekday()
        for uf in ufs:
            try:
                conteudo = self.http.bytes(f"{BASE}/listaweb/Lista_imoveis_{uf}.csv")
            except Exception as e:  # noqa: BLE001
                self.avisar(f"{uf}: {e}")
                continue
            regs = ler_csv(conteudo, uf)
            self.avisar(f"{uf}: {len(regs)} imóveis na lista")
            for d in regs:
                l = lote_do_csv(d)
                # detalhe dos imóveis novos + 1/7 dos antigos por dia (cada um é revisto 1x por semana)
                if l.id_origem not in conhecidos or int(l.id_origem[-3:] or 0) % 7 == hoje:
                    try:
                        completar_com_detalhe(l, self.http.get(l.url))
                    except Exception as e:  # noqa: BLE001
                        self.avisar(f"detalhe {l.id_origem}: {e}")
                yield finalizar(l)
