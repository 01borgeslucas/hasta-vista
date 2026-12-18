"""Leitura de campos a partir do TEXTO de um cartão ou da página de um lote.

Funciona sem depender do HTML de cada site: procura rótulos que os leiloeiros brasileiros
usam ("1º Leilão", "2ª Praça", "Lance mínimo", "Avaliação", "Matrícula", "Processo"...).
"""
from __future__ import annotations

import re

from ..normalize import processo_cnj
from ..util import area_m2, data_hora, dinheiro, uf_de

_DIN = r"R\$\s*([\d.]+(?:,\d{1,2})?)"
_DATA = r"(\d{1,2}/\d{1,2}/\d{2,4}(?:\s*(?:às|as|a partir das|-|,)?\s*\d{1,2}\s*[:hH]\s*\d{0,2})?)"

# rótulos de praça: "1º Leilão", "1ª Praça", "Primeiro leilão", "2º leilão", "Praça única", "Leilão único"
_PRACA = re.compile(
    r"(?P<n>1|2|3|primeir[oa]|segund[oa]|terceir[oa]|[úu]nic[oa])\s*[ºª°o]?\s*(?:leil[ãa]o|pra[çc]a|hasta)"
    r"|(?:leil[ãa]o|pra[çc]a|hasta)\s*(?P<n2>[úu]nic[oa])",
    re.I,
)
_NUM = {"1": 1, "primeiro": 1, "primeira": 1, "2": 2, "segundo": 2, "segunda": 2, "3": 3, "terceiro": 3, "terceira": 3}


def pracas(texto: str) -> list[dict]:
    """[{'numero': 1, 'data': datetime, 'valor': float}, ...] na ordem em que aparecem."""
    out = []
    marcos = list(_PRACA.finditer(texto))
    for i, m in enumerate(marcos):
        fim = marcos[i + 1].start() if i + 1 < len(marcos) else min(len(texto), m.end() + 220)
        trecho = texto[m.end():fim]
        rotulo = (m.group("n") or m.group("n2") or "").lower()
        n = _NUM.get(rotulo.replace("ú", "u"), 0)
        d = re.search(_DATA, trecho)
        v = re.search(_DIN, trecho)
        if not (d or v):
            continue
        p = {"numero": n, "data": data_hora(d.group(1)) if d else None, "valor": dinheiro(v.group(1)) if v else None}
        if not any(x["numero"] == p["numero"] and x["data"] == p["data"] for x in out):
            out.append(p)
    return out


def _depois(rotulos: str, texto: str, padrao: str = _DIN, janela: int = 80):
    m = re.search(rf"(?:{rotulos})\s*[:\-–]?\s*(?:.{{0,{janela}}}?)" + padrao, texto, re.I | re.S)
    return m.group(1) if m else None


def campos(texto: str) -> dict:
    """Extrai o que der do texto; o que não achar fica de fora."""
    t = re.sub(r"[ \t\xa0]+", " ", texto or "")
    out: dict = {}
    if v := _depois(r"valor\s+de\s+avalia[çc][ãa]o|avalia[çc][ãa]o|avaliado\s+em|valor\s+avaliado", t):
        out["avaliacao"] = dinheiro(v)
    if v := _depois(r"lance\s+m[íi]nimo|lance\s+inicial|valor\s+m[íi]nimo|pre[çc]o\s+m[íi]nimo|valor\s+de\s+venda|pre[çc]o", t, janela=40):
        out["lance"] = dinheiro(v)
    ps = pracas(t)
    if ps:
        out["pracas"] = ps
    if a := _depois(r"[áa]rea\s+privativa|[áa]rea\s+[úu]til", t, r"([\d.]+(?:,\d+)?\s*m)", 30):
        out["area_privativa"] = area_m2(a + "²")
    if a := _depois(r"[áa]rea\s+total|[áa]rea\s+constru[íi]da", t, r"([\d.]+(?:,\d+)?\s*m)", 30):
        out["area_total"] = area_m2(a + "²")
    if a := _depois(r"[áa]rea\s+do\s+terreno|terreno\s+(?:com|de)", t, r"([\d.]+(?:,\d+)?\s*(?:m|ha|hectares?))", 30):
        out["area_terreno"] = area_m2(a if a.endswith(("ha", "hectare", "hectares")) else a + "²")
    if m := re.search(r"matr[íi]cula\s*(?:n[º°o.]*|n[úu]mero)?\s*[:\-]?\s*([\d.]{2,12})", t, re.I):
        out["matricula"] = m.group(1).replace(".", "")
    if p := processo_cnj(t):
        out["processo"] = p
    if m := re.search(r"(?:endere[çc]o|localiza[çc][ãa]o|situado\s+(?:na|no|à))\s*[:\-]?\s*([^\n|]{8,140})", t, re.I):
        out["endereco"] = m.group(1).strip(" .;,")
    if m := re.search(r"(?:cidade\s*/\s*uf|munic[íi]pio)\s*[:\-]?\s*([A-ZÀ-Úa-zà-ú' .-]{3,40})\s*[/-]\s*([A-Z]{2})\b", t):
        out["cidade"], out["uf"] = m.group(1).strip(), m.group(2)
    if m := re.search(r"(?:comitente|vendedor|credor\s+fiduci[áa]rio|exequente)\s*[:\-]\s*([^\n|]{3,90})", t, re.I):
        out["comitente"] = m.group(1).strip(" .;,")
    if m := re.search(r"(\d{1,2}[ªaº]?\s*vara[^\n|,.;]{3,80})", t, re.I):
        out.setdefault("comitente", m.group(1).strip())
        out["modalidade"] = "Judicial"
    if re.search(r"\bextrajudicial\b|lei\s*(?:n[º°.]*\s*)?9\.?514|aliena[çc][ãa]o\s+fiduci[áa]ria", t, re.I):
        out.setdefault("modalidade", "Extrajudicial")
    elif re.search(r"\bjudicial\b|hasta\s+p[úu]blica|processo\s+n|\bvara\b", t, re.I):
        out.setdefault("modalidade", "Judicial")
    elif re.search(r"venda\s+direta", t, re.I):
        out.setdefault("modalidade", "Venda direta")
    if re.search(r"\bdesocupad", t, re.I):
        out["ocupacao"] = "Desocupado"
    elif re.search(r"\bocupad", t, re.I):
        out["ocupacao"] = "Ocupado"
    return out


def cidade_uf_do_titulo(titulo: str) -> tuple[str | None, str | None]:
    """'… - Goiânia/GO', '… em Feira de Santana - BA', '… - Rio de Janeiro - RJ'."""
    m = re.search(r"([A-ZÀ-Ú][\wÀ-ú' .-]{2,40}?)\s*[/-]\s*([A-Z]{2})\s*\)?\s*$", (titulo or "").strip())
    if m and uf_de(m.group(2)):
        cidade = re.split(r"\s+-\s+|\s+em\s+|,\s*", m.group(1))[-1].strip()
        return cidade, m.group(2)
    return None, None
