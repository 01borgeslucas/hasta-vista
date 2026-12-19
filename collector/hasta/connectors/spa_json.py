"""Conector para sites feitos em JavaScript (Santander Imóveis, Inter, vitrine Bradesco, Sold,
Exe-PJe dos TRTs etc.).

Abre a listagem num navegador, guarda as respostas JSON que a página recebe da API dela e
procura nessas respostas as listas de lotes, reconhecendo os campos pelo nome (titulo,
valor, cidade, data…). Quando a API já é conhecida, o perfil pode apontá-la em "api" e o
conector a chama direto, página a página, sem navegador.

Perfil (sources/perfis/<dominio>.json):
  listagens   páginas a abrir no navegador
  clicar      expressão regular do botão a clicar depois de abrir (ex.: "pesquisar|buscar")
  rolar       quantas vezes rolar a página (listas com rolagem infinita)
  api         URL da API com {pagina} (ex.: ".../api/lotes?page={pagina}&size=50")
  url_lote    modelo do link do lote com campos do item (ex.: "https://site/lote/{id}")
  so_imoveis  false para não filtrar (fonte que só tem imóveis)
"""
from __future__ import annotations

import re
from typing import Iterator
from urllib.parse import urljoin, urlparse

from ..enrich import finalizar
from ..extract.texto import campos, cidade_uf_do_titulo
from ..models import Lote, Praca
from ..util import area_m2, chave, data_hora, dinheiro, id_curto, inteiro, uf_de
from .base import Conector
from .leilojus import e_imovel

CHAVES = {
    "titulo": ("titulo", "title", "nome", "name", "descricaoresumida", "resumo", "headline", "chamada", "apelido", "nomelote", "nomeimovel"),
    "descricao": ("descricao", "description", "detalhes", "detalhe", "texto", "observacao", "observacoes", "descricaocompleta",
                  "descricaobem", "descricaolote"),
    "valor": ("lanceminimo", "valorlanceminimo", "lanceinicial", "valorinicial", "valorminimo", "valor", "preco", "price",
              "valorvenda", "valoratual", "lanceatual", "minimumbid", "initialbid", "valorlance", "precovenda", "valorprimeiroleilao"),
    "avaliacao": ("avaliacao", "valoravaliacao", "valordeavaliacao", "appraisal", "valormercado", "valoravaliado"),
    "data": ("dataleilao", "datahoraleilao", "datainicio", "datafim", "dataencerramento", "encerramento", "enddate", "data",
             "dataprimeiroleilao", "datapraca", "datahora", "dataprimeirapraca", "inicio", "fim"),
    "data2": ("datasegundoleilao", "data2leilao", "segundapraca", "datasegundapraca", "datahorasegundoleilao"),
    "valor2": ("valorsegundoleilao", "lancesegundoleilao", "valor2leilao", "valorsegundapraca", "lanceminimosegundoleilao"),
    "cidade": ("cidade", "municipio", "city", "nomecidade", "localidade", "nomemunicipio"),
    "uf": ("uf", "estado", "state", "siglauf", "siglaestado", "sguf"),
    "bairro": ("bairro", "neighborhood", "district"),
    "endereco": ("endereco", "logradouro", "address", "enderecocompleto", "localizacao"),
    "foto": ("foto", "imagem", "image", "thumbnail", "thumb", "urlimagem", "urlfoto", "fotoprincipal", "imagemprincipal",
             "capa", "cover", "fotos", "imagens", "images", "fotocapa"),
    "url": ("url", "link", "permalink", "urllote", "urldetalhe", "href", "urlpublica"),
    "id": ("id", "codigo", "idlote", "loteid", "code", "identificador", "slug", "idbem", "idimovel"),
    "categoria": ("categoria", "tipo", "category", "tipobem", "tipoimovel", "subcategoria", "segmento", "classe"),
    "processo": ("processo", "numeroprocesso", "nprocesso", "numerodoprocesso", "nrprocesso"),
    "area": ("areaprivativa", "areautil", "areaconstruida", "areatotal", "area", "metragem", "areaterreno", "areastotalvalue"),
    "quartos": ("quartos", "dormitorios", "bedrooms", "qtdquartos"),
    "vagas": ("vagas", "vagasgaragem", "garagens", "qtdvagas"),
    "comitente": ("comitente", "vendedor", "seller", "credor", "instituicao", "nomecomitente", "vendedorname"),
}
_INDICE = {c: campo for campo, cs in CHAVES.items() for c in cs}


def achatar(obj, prefixo: str = "", fundo: int = 0, saida: dict | None = None) -> dict:
    """Junta os campos de um item (e de objetos dentro dele) num dicionário simples."""
    saida = {} if saida is None else saida
    if isinstance(obj, dict) and fundo <= 3:
        for k, v in obj.items():
            ch = chave(str(k))
            if isinstance(v, (dict, list)):
                if isinstance(v, list) and v and all(isinstance(x, str) for x in v[:3]):
                    saida.setdefault(ch, v[0])
                elif isinstance(v, list) and v and isinstance(v[0], dict) and ch in ("fotos", "imagens", "images", "midias"):
                    url = next((x for x in v[0].values() if isinstance(x, str) and x.startswith(("http", "/"))), None)
                    if url:
                        saida.setdefault(ch, url)
                else:
                    achatar(v, ch, fundo + 1, saida)
            elif v not in (None, ""):
                saida.setdefault(ch, v)
                if prefixo:
                    saida.setdefault(prefixo + ch, v)
    return saida


def campos_do_item(item: dict) -> dict:
    plano = achatar(item)
    out: dict = {}
    for k, v in plano.items():
        campo = _INDICE.get(k)
        if campo and campo not in out:
            out[campo] = v
    return out


def _pontos(item: dict) -> int:
    c = campos_do_item(item)
    return (("titulo" in c or "descricao" in c) * 2 + ("valor" in c or "avaliacao" in c) + ("data" in c)
            + ("cidade" in c or "uf" in c or "endereco" in c))


def achar_listas(obj, fundo: int = 0) -> list[list[dict]]:
    """Procura, numa resposta JSON qualquer, as listas que parecem lotes."""
    achadas = []
    if fundo > 6:
        return achadas
    if isinstance(obj, list):
        dicts = [x for x in obj if isinstance(x, dict)]
        if dicts and len(dicts) >= max(1, len(obj) // 2):
            amostra = dicts[:12]
            bons = sum(1 for x in amostra if _pontos(x) >= 4)
            if bons >= max(1, len(amostra) // 2):
                achadas.append(dicts)
                return achadas
        for x in obj[:50]:
            achadas += achar_listas(x, fundo + 1)
    elif isinstance(obj, dict):
        for v in obj.values():
            if isinstance(v, (dict, list)):
                achadas += achar_listas(v, fundo + 1)
    return achadas


def _cidade_uf(cidade, uf):
    cidade = str(cidade).strip() if cidade else None
    uf = uf_de(str(uf)) if uf else None
    if cidade:
        m = re.match(r"(.+?)\s*[/\-–,]\s*([A-Z]{2})$", cidade)
        if m:
            cidade, uf = m.group(1).strip(), uf or m.group(2)
    return cidade, uf


def lote_do_item(item: dict, fonte: str, base: str, perfil: dict) -> Lote | None:
    c = campos_do_item(item)
    titulo = str(c.get("titulo") or "").strip()
    descricao = str(c.get("descricao") or "").strip()
    if not titulo and not descricao:
        return None
    categoria = str(c.get("categoria") or "")
    texto = " ".join([titulo, categoria, descricao])
    if perfil.get("so_imoveis", True) and not e_imovel(texto, bool(re.search(r"im[óo]v", categoria, re.I))):
        return None
    if c.get("url") and isinstance(c["url"], str):
        url = urljoin(base, c["url"])
    elif perfil.get("url_lote"):
        try:
            url = perfil["url_lote"].format(**{k: v for k, v in achatar(item).items()})
        except (KeyError, IndexError, ValueError):
            url = f"{base}#{c.get('id', '')}"
    else:
        url = f"{base}#{c.get('id', id_curto(titulo, descricao[:80]))}"
    cidade, uf = _cidade_uf(c.get("cidade"), c.get("uf"))
    if not cidade:
        c2, u2 = cidade_uf_do_titulo(titulo or descricao[:200])
        cidade, uf = c2 or cidade, uf or u2
    pracas = []
    for n, kd, kv in ((1, "data", "valor"), (2, "data2", "valor2")):
        d, v = data_hora(str(c[kd])) if c.get(kd) else None, dinheiro(c.get(kv))
        if d or v:
            pracas.append(Praca(n, d, v))
    extra = campos(texto)
    if not pracas and extra.get("pracas"):
        pracas = [Praca(p["numero"], p.get("data"), p.get("valor")) for p in extra["pracas"]]
    if not pracas and extra.get("lance"):
        pracas = [Praca(0, None, extra["lance"])]
    foto = c.get("foto")
    l = Lote(fonte=fonte, url=url, titulo=(titulo or descricao)[:160], uf=uf, cidade=cidade, bairro=c.get("bairro"),
             endereco=c.get("endereco") if isinstance(c.get("endereco"), str) else None, pracas=pracas,
             avaliacao=dinheiro(c.get("avaliacao")) or extra.get("avaliacao"), processo=c.get("processo"),
             comitente=c.get("comitente") if isinstance(c.get("comitente"), str) else None, descricao=descricao or None,
             area_privativa=area_m2(str(c["area"])) if c.get("area") else None,
             quartos=inteiro(str(c["quartos"])) if c.get("quartos") else None,
             vagas=inteiro(str(c["vagas"])) if c.get("vagas") else None,
             fotos=[urljoin(base, foto)] if isinstance(foto, str) and foto else [],
             id_origem=str(c.get("id")) if c.get("id") is not None else None)
    return finalizar(l, categoria or None, perfil.get("modalidade") or extra.get("modalidade"))


class SpaJson(Conector):
    nome = "spa_json"

    def _de_api(self, modelo: str) -> Iterator[Lote]:
        vistos = set()
        ini, passo = int(self.perfil.get("pagina_inicial", 1)), int(self.perfil.get("passo", 1))
        for pagina in range(ini, int(self.perfil.get("max_paginas", 60)) + 1):
            if self.tempo_esgotado():
                break
            dados = self.http.get(modelo.format(pagina=pagina, offset=(pagina - ini) * passo), json_=True)
            novos = 0
            for lista in achar_listas(dados):
                for item in lista:
                    l = lote_do_item(item, self.dominio, modelo, self.perfil)
                    if l and l.url not in vistos:
                        vistos.add(l.url)
                        novos += 1
                        yield l
            if not novos:
                break

    def coletar(self) -> Iterator[Lote]:
        if self.perfil.get("api"):
            yield from self._de_api(self.perfil["api"])
            return
        urls = self.perfil.get("listagens") or [self.fonte.get("url_inicial") or f"https://{self.dominio}/"]
        vistos, apis = set(), []
        for url in urls:
            if self.tempo_esgotado():
                break
            cap = self.http.capturar(url, esperar_ms=int(self.perfil.get("esperar_ms", 4500)),
                                     clicar=self.perfil.get("clicar"), rolar=int(self.perfil.get("rolar", 0)))
            for j in cap["jsons"]:
                p = urlparse(j["url"])
                apis.append(f"{p.netloc}{p.path}")
                for lista in achar_listas(j["dados"]):
                    for item in lista:
                        l = lote_do_item(item, self.dominio, url, self.perfil)
                        if l and l.url not in vistos:
                            vistos.add(l.url)
                            yield l
        if apis:
            # Registrado na saúde da coleta: com isso dá para escrever um conector direto da API depois.
            self.avisar("APIs vistas: " + ", ".join(list(dict.fromkeys(apis))[:6]))


class ExePje(SpaJson):
    """Consulta pública de leilões do Exe-PJe, o sistema de execução usado por todos os TRTs
    (https://pje.trtN.jus.br/exe-pje/consulta-publica/leilao-judicial). Os servidores do PJe
    recusam acessos de fora do Brasil, por isso esta fonte roda na máquina brasileira."""

    nome = "exe_pje"
    requer_ip_br = True

    def coletar(self) -> Iterator[Lote]:
        if not self.perfil.get("listagens") and not self.perfil.get("api"):
            self.perfil = {"listagens": [f"https://{self.dominio}/exe-pje/consulta-publica/leilao-judicial"],
                           "clicar": "pesquis|consult|buscar|filtrar", "esperar_ms": 6000, **self.perfil}
        for l in super().coletar():
            l.modalidade = "Judicial"
            l.extras.setdefault("tribunal", self.dominio.split(".")[1].upper())
            yield l
