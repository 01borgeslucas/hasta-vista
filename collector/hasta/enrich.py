"""Etapa comum a todos os conectores: completa e padroniza um Lote."""
from __future__ import annotations

import re

from . import geo
from .models import Lote
from .extract.texto import local_do_texto
from .normalize import banco, banco_no_texto, bairro_do_titulo, dados_do_texto, modalidade, processo_cnj, tipo_imovel
from .util import agora, chave, id_curto

# Regiões administrativas do DF: o município é Brasília e a RA funciona como bairro.
RAS_DF = {chave(x): x for x in (
    "Plano Piloto", "Asa Sul", "Asa Norte", "Lago Sul", "Lago Norte", "Sudoeste", "Octogonal", "Cruzeiro", "Noroeste",
    "Taguatinga", "Ceilândia", "Samambaia", "Santa Maria", "Gama", "Recanto das Emas", "Riacho Fundo", "Riacho Fundo II",
    "Guará", "Águas Claras", "Vicente Pires", "Arniqueira", "Núcleo Bandeirante", "Candangolândia", "Park Way",
    "Sobradinho", "Sobradinho II", "Planaltina", "Paranoá", "Itapoã", "São Sebastião", "Jardim Botânico", "Brazlândia",
    "Varjão", "Fercal", "SIA", "SCIA", "Estrutural", "Sol Nascente", "Pôr do Sol", "Setor de Indústria e Abastecimento")}
_RA_NO_TEXTO = re.compile(r"\b(" + "|".join(sorted((re.escape(v) for v in RAS_DF.values()), key=len, reverse=True)) + r")\b", re.I)


_SETORES_DF = [(re.compile(p, re.I), b) for p, b in (
    (r"\b(SQS|SCLS|SHCS|SEPS|SGAS|SHIGS|SCRS|EQS)\b|\bSCL\s*/?\s*Sul\b", "Asa Sul"),
    (r"\b(SQN|SCLN|SHCN|SEPN|SGAN|SCRN|EQN)\b|\bSCL\s*/?\s*Norte\b", "Asa Norte"),
    (r"\b(SQSW|CLSW|CCSW)\b", "Sudoeste"), (r"\b(SQNW|CLNW)\b", "Noroeste"),
    (r"\bSHIS\b|\bQI\s?\d+\s.*Lago Sul", "Lago Sul"), (r"\bSHIN\b", "Lago Norte"),
    (r"\b(SIG|SIG/Sul)\b", "Setor de Indústrias Gráficas"), (r"\b(SAI|SIA)\b", "SIA"))]


def _df(lote: Lote) -> None:
    """No DF, troca a RA informada como cidade por Brasília e guarda a RA como bairro."""
    if lote.uf != "DF":
        return
    ra = RAS_DF.get(chave(lote.cidade or ""))
    if not ra:
        m = _RA_NO_TEXTO.search(" ".join(filter(None, (lote.cidade, lote.titulo, lote.descricao, lote.extras.get("vara")))))
        ra = RAS_DF.get(chave(m.group(1))) if m else None
    if ra or not lote.cidade or chave(lote.cidade) in ("brasilia", "df", "distritofederal"):
        lote.cidade = "Brasília"
        if not ra:
            texto = " ".join(filter(None, (lote.titulo, lote.descricao)))
            ra = next((b for rx, b in _SETORES_DF if rx.search(texto)), None)
        lote.bairro = lote.bairro or ra


def _limpar_pracas(lote: Lote) -> None:
    """Texto de anúncio traz muitos valores e datas (avaliação atualizada, incremento, débitos,
    editais anteriores). Fica uma praça por número, a mais plausível, e saem valores absurdos."""
    from datetime import datetime
    from .util import BRT
    agora_ = agora()
    piso = max(1000.0, (lote.avaliacao or 0) * 0.05)
    boas = [p for p in lote.pracas if p.valor is None or p.valor >= piso]
    escolhida: dict = {}
    for p in boas:
        nota = ((p.data or datetime.min.replace(tzinfo=BRT)) >= agora_, p.valor is not None,
                p.data or datetime.min.replace(tzinfo=BRT))
        if p.numero not in escolhida or nota > escolhida[p.numero][0]:
            escolhida[p.numero] = (nota, p)
    lote.pracas = [x[1] for _, x in sorted(escolhida.items(), key=lambda kv: kv[0] if kv[0] else 99)]
    # 2ª praça antes da 1ª, ou mais cara que a 1ª, é sinal de leitura errada: mantém só a 1ª
    p1 = next((p for p in lote.pracas if p.numero == 1), None)
    p2 = next((p for p in lote.pracas if p.numero == 2), None)
    if p1 and p2 and ((p1.data and p2.data and p2.data < p1.data) or (p1.valor and p2.valor and p2.valor > p1.valor * 1.01)):
        lote.pracas = [p for p in lote.pracas if p.numero != 2]


_PALAVRAS_RURAIS = re.compile(r"fazenda|s[íi]tio|ch[áa]cara|gleba|rural|hectare|\bha\b|alqueire", re.I)


def _tipo_pela_area(lote: Lote) -> None:
    """Área de hectares não é garagem, apartamento ou sala."""
    area = lote.area_terreno or lote.area_total or lote.area_privativa
    if area and area >= 20000 and lote.tipo in ("Garagem/Box", "Apartamento", "Comercial", "Outros"):
        texto = " ".join(filter(None, (lote.titulo, lote.descricao)))
        lote.tipo = "Rural" if _PALAVRAS_RURAIS.search(texto) or area >= 100000 else "Terreno"


def finalizar(lote: Lote, categoria: str | None = None, modalidade_txt: str | None = None) -> Lote:
    lote.tipo = tipo_imovel(categoria or lote.tipo, lote.titulo)
    if lote.tipo == "Outros" and lote.descricao:
        lote.tipo = tipo_imovel(None, lote.descricao[:240])
    lote.modalidade = modalidade(modalidade_txt or lote.modalidade, lote.fonte) or lote.modalidade
    # Em leilão judicial, banco citado no texto costuma ser o credor do processo, não quem vende.
    if lote.modalidade == "Judicial":
        lote.banco = banco(lote.comitente)
    else:
        lote.banco = lote.banco or banco(lote.comitente) or banco_no_texto(" ".join(filter(None, (lote.titulo, lote.descricao))))
    if not (lote.uf and geo.municipio(lote.uf, lote.cidade)):
        # cidade ausente ou não reconhecida: procura no título, no endereço e na descrição
        c, u = local_do_texto(" . ".join(filter(None, (lote.titulo, lote.endereco, (lote.descricao or "")[:1500]))), lote.uf)
        if c or (u and not lote.uf):
            lote.cidade, lote.uf = c or lote.cidade, u or lote.uf
    _df(lote)
    lote.cidade = geo.nome_oficial(lote.uf, lote.cidade) or lote.cidade
    if not lote.bairro:
        lote.bairro = bairro_do_titulo(lote.titulo, lote.cidade)

    texto = " ".join(x for x in (lote.titulo, lote.descricao or "") if x)
    d = dados_do_texto(texto)
    if lote.area_privativa is None and lote.area_total is None and lote.area_terreno is None and "area" in d:
        if lote.tipo in ("Terreno", "Rural", "Gleba"):
            lote.area_terreno = d["area"]
        else:
            lote.area_privativa = d["area"]
    lote.quartos = lote.quartos if lote.quartos is not None else d.get("quartos")
    lote.vagas = lote.vagas if lote.vagas is not None else d.get("vagas")
    if lote.ocupacao in (None, "", "Não informado") and d.get("ocupacao"):
        lote.ocupacao = d["ocupacao"]
    for k in ("aceita_fgts", "aceita_financiamento", "aceita_parcelamento"):
        if getattr(lote, k) is None and k in d:
            setattr(lote, k, d[k])
    lote.processo = lote.processo or processo_cnj(texto)

    # ordem das praças e consistência
    _limpar_pracas(lote)
    _tipo_pela_area(lote)

    if lote.lat is None and lote.uf:
        pt = geo.ponto_aproximado(lote.uf, lote.cidade, lote.url)
        if pt:
            lote.lat, lote.lng = pt
            lote.geo_precisao = "cidade"

    lote.id_origem = lote.id_origem or id_curto(lote.fonte, lote.url)
    lote.visto_em = lote.visto_em or agora()
    return lote


def desconto(lote: Lote, quando=None) -> tuple[float | None, str | None]:
    """Desconto do lance mínimo atual sobre a avaliação; sem avaliação, sobre o valor do 1º leilão.
    Devolve (fração, base) — base é 'avaliacao' ou '1a_praca'."""
    quando = quando or agora()
    lance = lote.lance_minimo(quando)
    if not lance:
        return None, None
    if lote.avaliacao and lote.avaliacao > 0:
        return round(1 - lance / lote.avaliacao, 4), "avaliacao"
    primeira = next((p.valor for p in lote.pracas if p.numero == 1 and p.valor), None)
    if primeira and primeira > lance:
        return round(1 - lance / primeira, 4), "1a_praca"
    return None, None
