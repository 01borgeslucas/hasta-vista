"""Funções de apoio: texto, dinheiro, datas, áreas e UFs.

Tudo aqui é puro (sem rede) e testado em tests/test_util.py.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import datetime, timedelta, timezone

# Horário de Brasília (sem horário de verão desde 2019).
BRT = timezone(timedelta(hours=-3))

UFS = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia",
    "CE": "Ceará", "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás",
    "MA": "Maranhão", "MT": "Mato Grosso", "MS": "Mato Grosso do Sul", "MG": "Minas Gerais",
    "PA": "Pará", "PB": "Paraíba", "PR": "Paraná", "PE": "Pernambuco", "PI": "Piauí",
    "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte", "RS": "Rio Grande do Sul",
    "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina", "SP": "São Paulo",
    "SE": "Sergipe", "TO": "Tocantins",
}
_UF_POR_NOME = {}


def sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c))


def chave(s: str) -> str:
    """Forma canônica para comparar nomes: minúsculas, sem acento, só letras/números."""
    s = sem_acento(s or "").lower().replace("'", "").replace("’", "")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def slug(s: str, maximo: int = 90) -> str:
    return chave(s).replace(" ", "-")[:maximo].strip("-")


def uf_de(texto: str | None) -> str | None:
    """Aceita 'SP', 'sp', 'São Paulo', 'SAO PAULO' e devolve a sigla."""
    if not texto:
        return None
    t = texto.strip()
    if t.upper() in UFS:
        return t.upper()
    if not _UF_POR_NOME:
        for sigla, nome in UFS.items():
            _UF_POR_NOME[chave(nome)] = sigla
    return _UF_POR_NOME.get(chave(t))


_RE_DINHEIRO = re.compile(r"(?:R\$\s*)?(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?|\d+(?:\.\d{1,2})?)")


def dinheiro(valor) -> float | None:
    """'R$ 1.234.567,89' -> 1234567.89 ; '1234.5' -> 1234.5 ; números passam direto."""
    if valor is None:
        return None
    if isinstance(valor, (int, float)):
        return float(valor) if valor == valor else None
    s = str(valor).strip()
    if not s:
        return None
    s = s.replace("\xa0", " ")
    m = _RE_DINHEIRO.search(s)
    if not m:
        return None
    n = m.group(1)
    if "," in n:
        n = n.replace(".", "").replace(",", ".")
    elif n.count(".") >= 1 and re.fullmatch(r"\d{1,3}(\.\d{3})+", n):
        n = n.replace(".", "")
    try:
        v = float(n)
    except ValueError:
        return None
    if re.search(r"\bmil\b", s, re.I) and v < 100000:
        v *= 1000
    elif re.search(r"\bmilh(ão|ao|ões|oes)\b", s, re.I) and v < 100000:
        v *= 1_000_000
    return v


_RE_DATA = re.compile(
    r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})(?:\D{0,6}?(\d{1,2})\s*(?:[:hH]\s*(\d{2})?)?)?"
)


def data_hora(texto) -> datetime | None:
    """'16/12/2026 10:00', '16/12/2026 às 14h30', '2026-12-16T10:00:00' -> datetime com fuso de Brasília."""
    if not texto:
        return None
    if isinstance(texto, datetime):
        return texto if texto.tzinfo else texto.replace(tzinfo=BRT)
    s = str(texto).strip()
    iso = re.match(r"(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?", s)
    if iso:
        a, me, d, h, mi = iso.groups()
        return datetime(int(a), int(me), int(d), int(h or 0), int(mi or 0), tzinfo=BRT)
    m = _RE_DATA.search(s)
    if not m:
        return None
    d, me, a, h, mi = m.groups()
    a = int(a)
    if a < 100:
        a += 2000
    try:
        return datetime(a, int(me), int(d), int(h or 0) if h and int(h) < 24 else 0, int(mi or 0), tzinfo=BRT)
    except ValueError:
        return None


_RE_AREA = re.compile(
    r"(\d{1,3}(?:\.\d{3})*(?:,\d+)?|\d+(?:,\d+)?)\s*(m²|m2|mts²|metros quadrados|ha\b|hectares?|alqueires?)",
    re.I,
)


def area_m2(texto) -> float | None:
    """Primeira área citada no texto, em m². Converte hectares e alqueires (paulista, 24.200 m²)."""
    if texto is None:
        return None
    if isinstance(texto, (int, float)):
        return float(texto)
    m = _RE_AREA.search(str(texto))
    if not m:
        v = dinheiro(texto)
        return v
    n, unidade = m.groups()
    v = float(n.replace(".", "").replace(",", "."))
    u = unidade.lower()
    if u.startswith("ha") or u.startswith("hect"):
        v *= 10_000
    elif u.startswith("alq"):
        v *= 24_200
    return v


def inteiro(texto) -> int | None:
    if texto is None or texto == "":
        return None
    m = re.search(r"\d+", str(texto))
    return int(m.group()) if m else None


def id_curto(*partes: str) -> str:
    h = hashlib.sha1("|".join(p or "" for p in partes).encode()).hexdigest()
    return h[:12]


def agora() -> datetime:
    return datetime.now(BRT)
