"""Normalização: transforma o que cada site escreve no vocabulário único do Hasta Vista."""
from __future__ import annotations

import re

from .util import area_m2, chave, inteiro

# ---------------------------------------------------------------- tipo de imóvel
_TIPOS = [
    # (padrão em texto canônico, tipo) — a ordem importa: o mais específico primeiro
    (r"\bvaga(s)? de garagem\b|\bbox\b|\bgaragem\b(?!.*\b(casa|apartamento|sobrado)\b)", "Garagem/Box"),
    (r"\bapartamento|\bapto\b|\bap\b|\bcobertura\b|\bflat\b|\bkitnet|\bstudio\b|\bloft\b|\bduplex\b|\btriplex\b", "Apartamento"),
    (r"\bfazenda|\bsitio\b|\bchacara|\brural\b|\bhectare|\bgleba rural|\bagricola|\bpasto", "Rural"),
    (r"\bgleba", "Gleba"),
    (r"\bgalpao|\barmazem|\bbarracao|\bindustrial\b|\bdeposito\b", "Galpão"),
    (r"\bagencia bancaria|\bagencia\b", "Agência"),
    (r"\bpredio|\bedificio inteiro|\bedificacao comercial", "Prédio"),
    (r"\bsala comercial|\bloja|\bsala\b|\bconjunto comercial|\bponto comercial|\bcomercial|\bhotel|\bposto de combust|\bescritorio|\brestaurante", "Comercial"),
    (r"\bcasa|\bsobrado|\bresidencia|\bimovel residencial|\bedicula|\bassobradad", "Casa"),
    (r"\bterreno|\blote\b|\blotes\b|\barea urbana|\barea de terra|\bquadra\b", "Terreno"),
    (r"\barea publica|\bimovel da uniao", "Área pública"),
]
_TIPOS = [(re.compile(p), t) for p, t in _TIPOS]

_CATEGORIAS_DIRETAS = {
    "apartamentos": "Apartamento", "apartamento": "Apartamento", "casas": "Casa", "casa": "Casa",
    "terrenos e lotes": "Terreno", "terreno": "Terreno", "terrenos": "Terreno",
    "imoveis comerciais": "Comercial", "comercial": "Comercial", "loja sala comercial": "Comercial",
    "imoveis rurais": "Rural", "rural": "Rural", "area rural": "Rural", "galpao": "Galpão",
    "galpoes": "Galpão", "garagem": "Garagem/Box", "predio": "Prédio", "gleba": "Gleba",
    "area industrial": "Área industrial", "agencia": "Agência",
}


_UNIDADE_EM_BLOCO = re.compile(r"^\s*(?:unidade\s+|n[ºo°]\s*)?\d{2,4}\s*,?\s+(?:situad[oa]\s+n[oa]\s+|d[oa]\s+)?Bloco\b", re.I)


def tipo_imovel(categoria: str | None, titulo: str | None = None) -> str:
    c = chave(categoria or "")
    if c in _CATEGORIAS_DIRETAS:
        return _CATEGORIAS_DIRETAS[c]
    # endereço de unidade em bloco (comum no DF: "403, Bloco J4…", "Sala 213…") é apartamento/sala
    if titulo and _UNIDADE_EM_BLOCO.search(titulo):
        return "Apartamento"
    tit = chave(titulo or "")
    # o começo do título manda ("Terreno … Distrito Industrial" é terreno, não galpão)
    for texto in (c, " ".join(tit.split()[:3]), tit):
        for rx, t in _TIPOS:
            if rx.search(texto):
                return t
    return "Outros"


# ---------------------------------------------------------------- modalidade
def modalidade(texto: str | None, fonte: str | None = None) -> str | None:
    c = chave(texto or "")
    if not c:
        return "Comprei PGFN" if fonte and "pgfn" in fonte else None
    if "pgfn" in c or "comprei" in c:
        return "Comprei PGFN"
    if "sfi" in c:
        return "Leilão SFI"
    if "licitacao" in c:
        return "Licitação aberta"
    if "venda direta online" in c:
        return "Venda direta online"
    if "venda online" in c:
        return "Venda online"
    if "venda direta" in c or "compra direta" in c or "venda" == c:
        return "Venda direta"
    if "extrajudicial" in c or "alienacao fiduciaria" in c or "9 514" in c:
        return "Extrajudicial"
    if "judicial" in c or "vara" in c or "tribunal" in c or "processo" in c or "hasta" in c:
        return "Judicial"
    if "particular" in c:
        return "Particular"
    if "spu" in c or "uniao" in c or "governo" in c:
        return "Leilão público (governo)"
    return None


# ---------------------------------------------------------------- bancos / comitentes
_BANCOS = [
    (r"caixa economica|\bcaixa\b|\bcef\b", "Caixa"),
    (r"banco do brasil|\bbb\b", "Banco do Brasil"),
    (r"itau", "Itaú"),
    (r"santander", "Santander"),
    (r"bradesco", "Bradesco"),
    (r"intermedium|banco inter\b|\binter\b", "Banco Inter"),
    (r"btg", "BTG Pactual"),
    (r"\bbrb\b|banco de brasilia", "BRB"),
    (r"banrisul", "Banrisul"),
    (r"sicredi", "Sicredi"),
    (r"sicoob", "Sicoob"),
    (r"credisis", "Credisis"),
    (r"porto bank|porto seguro", "Porto"),
    (r"\bpan\b|banco pan", "Banco Pan"),
    (r"bari", "Banco Bari"),
    (r"daycoval", "Daycoval"),
    (r"safra", "Safra"),
    (r"nordeste|\bbnb\b", "Banco do Nordeste"),
    (r"emgea", "Emgea"),
    (r"embracon", "Embracon"),
    (r"c6", "C6 Bank"),
]
_BANCOS = [(re.compile(p), b) for p, b in _BANCOS]


def banco(comitente: str | None) -> str | None:
    c = chave(comitente or "")
    if not c or "outros" in c:
        return None
    for rx, b in _BANCOS:
        if rx.search(c):
            return b
    return None


_BANCO_NO_TEXTO = re.compile(
    r"caixa economica|imovel caixa|\bcef\b|banco do brasil|banco santander|santander|itau|bradesco|banco inter\b|"
    r"intermedium|btg pactual|banrisul|sicredi|sicoob|banco pan\b|porto bank|daycoval|banco safra|emgea|"
    r"banco do nordeste|\bbrb\b|credisis|banco bari"
)


def banco_no_texto(texto: str | None) -> str | None:
    """Banco citado explicitamente num cartão/descrição (padrões estritos: 'caixa' sozinha não conta)."""
    m = _BANCO_NO_TEXTO.search(chave(texto or ""))
    return banco(m.group()) if m else None


# ---------------------------------------------------------------- dados que vêm no texto
_RE_VAGAS = re.compile(r"(\d{1,2})\s*vagas?", re.I)
_RE_QUARTOS = re.compile(r"(\d{1,2})\s*(?:quartos?|dormit[óo]rios?|dorms?\.?|su[íi]tes?|qtos?\(?s?\)?)", re.I)


def dados_do_texto(texto: str | None) -> dict:
    """Extrai área, quartos, vagas, ocupação e formas de pagamento de um título/descrição."""
    t = texto or ""
    c = chave(t)
    out: dict = {}
    if (a := area_m2(t)) and re.search(r"m²|m2|ha\b|hectare|alqueire", t, re.I):
        out["area"] = a
    if m := _RE_QUARTOS.search(t):
        out["quartos"] = int(m.group(1))
    if m := _RE_VAGAS.search(t):
        out["vagas"] = int(m.group(1))
    if re.search(r"\bdesocupad", c):
        out["ocupacao"] = "Desocupado"
    elif re.search(r"\bocupad", c):
        out["ocupacao"] = "Ocupado"
    if re.search(r"aceita fgts|utilizacao do fgts|uso do fgts|\bfgts\b(?! nao)", c) and "nao aceita fgts" not in c:
        out["aceita_fgts"] = True
    if "nao aceita fgts" in c:
        out["aceita_fgts"] = False
    if re.search(r"aceita financiamento|financiamento bancario|permite financiamento", c):
        out["aceita_financiamento"] = True
    if re.search(r"parcelad|parcelamento|em ate \d+ (parcelas|vezes|meses)", c):
        out["aceita_parcelamento"] = True
    return out


def bairro_do_titulo(titulo: str, cidade: str | None) -> str | None:
    """'Casa 479 m² - Jardim Satélite - São José dos Campos - SP' -> 'Jardim Satélite'."""
    partes = [p.strip() for p in re.split(r"\s+-\s+", titulo or "") if p.strip()]
    if len(partes) >= 3 and cidade and chave(partes[-2]) == chave(cidade):
        return partes[-3] if len(partes) >= 3 else None
    if len(partes) >= 3 and cidade and chave(partes[-1]).startswith(chave(cidade)):
        return partes[-2]
    return None


def processo_cnj(texto: str | None) -> str | None:
    m = re.search(r"\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b", texto or "")
    return m.group() if m else None
