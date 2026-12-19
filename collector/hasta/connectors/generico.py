"""Conector universal para a cauda longa de sites de leiloeiros.

1. Acha as páginas de listagem de imóveis (perfil do site ou descoberta pelo menu).
2. Em cada listagem, reconhece os links de lote pelo formato e lê o texto de cada cartão.
3. Segue a paginação até o limite.
4. Abre a página do lote (só dos novos ou incompletos) e completa com JSON-LD, regras de texto,
   fotos, edital e matrícula; se ainda faltar o essencial e houver chave de IA, usa a IA.
"""
from __future__ import annotations

import re
from typing import Iterator
from urllib.parse import urljoin, urlparse

from ..enrich import finalizar
from ..extract import llm, paginas, texto as tx
from ..http import Bloqueado
from ..models import Lote, Praca
from ..normalize import tipo_imovel
from ..util import area_m2, chave, data_hora, uf_de
from .base import Conector
from .spa_json import achar_listas, lote_do_item

_MENU_IMOVEIS = re.compile(r"im[óo]ve(l|is)|imovei|real-estate|categoria[s]?/imov|tipo=imov|segmento=imov", re.I)
_NAO_IMOVEL = re.compile(r"\b(ve[íi]culos?|carros?|motos?|caminh[õo]es|caminh[ãa]o|[ôo]nibus|trator|m[áa]quinas?|sucata|semoventes?|bovinos|equipamentos?|eletr[ôo]nicos?|celular|notebook|joias?)\b", re.I)


_PRECO_OU_DATA = re.compile(r"R\$|\d{1,2}/\d{1,2}/\d{2,4}|lance|pra[çc]a|leil[ãa]o\s*:", re.I)


def titulo_do_cartao(cartao, url: str) -> str:
    for h in cartao.find_all(["h1", "h2", "h3", "h4", "h5"]):
        t = h.get_text(" ", strip=True)
        if len(t) > 8 and not _PRECO_OU_DATA.search(t):
            return t[:220]
    textos = [a.get_text(" ", strip=True) for a in cartao.find_all("a", href=True) if url.rstrip("/").endswith(a["href"].rstrip("/").split("?")[0][-40:])]
    textos = [t for t in textos if len(t) > 8 and not _PRECO_OU_DATA.search(t)]
    if textos:
        return max(textos, key=len)[:220]
    linhas = [x for x in cartao.get_text("\n", strip=True).split("\n") if len(x) > 8 and not _PRECO_OU_DATA.search(x)]
    return max(linhas[:8], key=len)[:220] if linhas else ""


def so_javascript(html: str) -> bool:
    """Página que só ganha conteúdo depois que o JavaScript roda (texto visível quase nulo)."""
    sem = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    visivel = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", sem)).strip()
    return len(visivel) < 250 and bool(re.search(r"<script[^>]+src=", html, re.I))


class Generico(Conector):
    nome = "generico"

    def _html(self, url: str) -> str:
        if self.perfil.get("renderizar"):
            return self.http.renderizar(url)
        html = self.http.get(url)
        if self.perfil.get("renderizar") is None and so_javascript(html):
            # página quase vazia sem os scripts: site feito em JavaScript
            self.avisar("página só em JavaScript; abrindo com navegador")
            self.perfil["renderizar"] = True
            return self.http.renderizar(url)
        return html

    def listagens(self) -> list[str]:
        if self.perfil.get("listagens"):
            return self.perfil["listagens"]
        inicio = self.fonte.get("url_inicial") or f"https://{self.dominio}/"
        doc = paginas.sopa(self._html(inicio))
        achadas = []
        for a in doc.find_all("a", href=True):
            rot = a.get_text(" ", strip=True) + " " + a["href"]
            u = urljoin(inicio, a["href"])
            if _MENU_IMOVEIS.search(rot) and urlparse(u).netloc.replace("www.", "") == self.dominio.replace("www.", ""):
                achadas.append(u.split("#")[0])
        achadas = list(dict.fromkeys(achadas))
        # Se os "menus" achados têm todos o mesmo formato com número (/lance/2434, /lance/2435…),
        # são lotes da página inicial, não menus: a listagem é a própria página inicial.
        formatos = {}
        for u in achadas:
            formatos[paginas.formato(u)] = formatos.get(paginas.formato(u), 0) + 1
        if achadas and max(formatos.values()) >= 2 and "#" in max(formatos, key=formatos.get):
            return [inicio]
        return achadas[:4] or [inicio]

    def coletar(self) -> Iterator[Lote]:
        max_pag = self.perfil.get("max_paginas", self.opcoes.get("max_paginas", 25))
        conhecidos = self.opcoes.get("conhecidos", set())  # URLs já completas em execuções anteriores
        max_det = self.perfil.get("max_detalhes", self.opcoes.get("max_detalhes", 150))
        detalhados, vistos = 0, set()
        self.listagens_cache = self.listagens()
        for lista in self.listagens_cache:
            fila, feitas = [lista], set()
            while fila and len(feitas) < max_pag:
                if self.tempo_esgotado():
                    self.avisar("tempo máximo da fonte atingido")
                    return
                url = fila.pop(0)
                if url in feitas:
                    continue
                feitas.add(url)
                try:
                    html = self._html(url)
                except Bloqueado as e:
                    self.avisar(f"bloqueado: {e}")
                    if url == lista and len(feitas) == 1 and lista == self.listagens_cache[0]:
                        return  # a primeira página do site está bloqueada: desiste da fonte
                    break       # página seguinte proibida (ex.: robots.txt veta ?pagina=): segue para a próxima listagem
                except Exception as e:  # noqa: BLE001
                    self.avisar(f"erro em {url}: {e}")
                    continue
                doc = paginas.sopa(html)
                padrao = self.perfil.get("padrao_lote")
                lotes = paginas.links_por_padrao(doc, url, padrao) if padrao else paginas.links_de_lotes(doc, url)
                if not lotes and not self.perfil.get("renderizar") and self.perfil.get("renderizar_se_vazio", True):
                    # Nada no HTML estático: muitos sites carregam os lotes depois, por JavaScript.
                    # Abre no navegador, procura os links de novo e, se não houver, lê a API que a página chamou.
                    try:
                        cap = self.http.capturar(url, esperar_ms=4500, rolar=2)
                    except Exception as e:  # noqa: BLE001
                        self.avisar(f"navegador falhou em {url}: {e}")
                        cap = None
                    if cap:
                        doc = paginas.sopa(cap["html"])
                        lotes = paginas.links_por_padrao(doc, url, padrao) if padrao else paginas.links_de_lotes(doc, url)
                        if lotes:
                            self.perfil["renderizar"] = True
                            self.avisar("lotes só aparecem com JavaScript; usando navegador")
                        else:
                            achou = 0
                            for j in cap["jsons"]:
                                for lista_json in achar_listas(j["dados"]):
                                    for item in lista_json:
                                        l = lote_do_item(item, self.dominio, url, {"so_imoveis": True, **self.perfil})
                                        if l and l.url not in vistos:
                                            vistos.add(l.url)
                                            achou += 1
                                            yield l
                            if achou:
                                self.avisar(f"{achou} lotes lidos da API da página: "
                                            + ", ".join(dict.fromkeys(urlparse(j['url']).path for j in cap["jsons"][:4])))
                cartoes = paginas.cartoes(doc, url, lotes)
                novos = 0
                for u in lotes:
                    if u in vistos:
                        continue
                    vistos.add(u)
                    novos += 1
                    l = self.de_cartao(u, cartoes.get(u))
                    incompleto = not (l.cidade and l.pracas and any(p.valor for p in l.pracas))
                    if (u not in conhecidos or incompleto) and detalhados < max_det and self.perfil.get("detalhar", True) \
                            and not self.tempo_esgotado():
                        detalhados += 1
                        try:
                            self.completar(l)
                        except Exception as e:  # noqa: BLE001
                            self.avisar(f"detalhe falhou {u}: {e}")
                    if self.e_imovel(l):
                        yield finalizar(l)
                if novos == 0:
                    break
                param = self.perfil.get("param_pagina")
                if param:
                    n = len(feitas) + 1
                    sep = "&" if "?" in lista else "?"
                    fila.append(f"{lista}{sep}{param}={n}")
                else:
                    fila.extend(p for p in paginas.proximas_paginas(doc, url, url) if p not in feitas)

    # ------------------------------------------------------------------ montagem do lote
    def de_cartao(self, url: str, cartao) -> Lote:
        titulo = titulo_do_cartao(cartao, url) if cartao is not None else ""
        texto = paginas.texto(cartao) if cartao is not None else ""
        c = tx.campos(texto)
        cidade, uf = c.get("cidade"), c.get("uf")
        if not cidade:
            cidade, uf = tx.cidade_uf_do_titulo(titulo)
        if not uf:  # o endereço da página costuma trazer /sp/santos/ ou -sp-
            m = re.search(r"/([a-z]{2})/([a-z0-9-]+)/", urlparse(url).path)
            if m and uf_de(m.group(1)):
                uf, cidade = m.group(1).upper(), cidade or m.group(2).replace("-", " ").title()
        l = Lote(fonte=self.dominio, url=url, titulo=titulo[:220], uf=uf, cidade=cidade,
                 endereco=c.get("endereco"), avaliacao=c.get("avaliacao"), comitente=c.get("comitente"),
                 processo=c.get("processo"), matricula=c.get("matricula"), modalidade=c.get("modalidade"),
                 ocupacao=c.get("ocupacao", "Não informado"), descricao=texto[:1500])
        for k in ("area_privativa", "area_total", "area_terreno"):
            if c.get(k):
                setattr(l, k, c[k])
        l.pracas = [Praca(p["numero"], p["data"], p["valor"]) for p in c.get("pracas", [])]
        if not l.pracas and c.get("lance"):
            l.pracas = [Praca(0, None, c["lance"])]
        l.tipo = tipo_imovel(None, titulo)
        return l

    def completar(self, l: Lote):
        html = self._html(l.url)
        doc = paginas.sopa(html)
        jl = paginas.dados_jsonld(doc)
        t = paginas.texto(paginas.sopa(html))
        c = tx.campos(t)
        h1 = doc.find("h1")
        if h1 and len(h1.get_text(strip=True)) > 8:
            l.titulo = h1.get_text(" ", strip=True)[:220]
        for k in ("endereco", "comitente", "processo", "matricula", "modalidade", "avaliacao"):
            if not getattr(l, k) and (c.get(k) or jl.get(k)):
                setattr(l, k, c.get(k) or jl.get(k))
        if (c.get("ocupacao") and l.ocupacao == "Não informado"):
            l.ocupacao = c["ocupacao"]
        if not l.cidade:
            l.cidade, l.uf = c.get("cidade") or jl.get("cidade"), uf_de(c.get("uf") or jl.get("uf"))
        if c.get("pracas") and (not l.pracas or len(c["pracas"]) > len(l.pracas)):
            l.pracas = [Praca(p["numero"], p["data"], p["valor"]) for p in c["pracas"]]
        if not l.pracas and (c.get("lance") or jl.get("lance")):
            l.pracas = [Praca(0, data_hora(jl.get("fim")), c.get("lance") or jl.get("lance"))]
        for k in ("area_privativa", "area_total", "area_terreno"):
            if not getattr(l, k) and c.get(k):
                setattr(l, k, c[k])
        l.fotos = l.fotos or jl.get("fotos") or paginas.fotos(doc, l.url)
        docs = paginas.documentos(doc, l.url)
        l.edital_url = l.edital_url or docs.get("edital_url")
        l.matricula_url = l.matricula_url or docs.get("matricula_url")
        if len(t) > len(l.descricao or ""):
            l.descricao = t[:4000]
        if not (l.cidade and l.pracas and any(p.valor for p in l.pracas)) and llm.disponivel():
            self.com_ia(l, t)

    def com_ia(self, l: Lote, t: str):
        d = llm.extrair(t, l.url)
        if not d:
            return
        if d.get("e_imovel") is False:
            l.extras["nao_imovel"] = True
            return
        for k in ("titulo", "bairro", "endereco", "cep", "comitente", "processo", "matricula", "modalidade", "ocupacao"):
            if d.get(k) and not getattr(l, k, None):
                setattr(l, k, d[k])
        l.cidade = l.cidade or d.get("cidade")
        l.uf = l.uf or uf_de(d.get("uf"))
        l.avaliacao = l.avaliacao or d.get("avaliacao")
        l.area_privativa = l.area_privativa or d.get("area_privativa_m2")
        l.area_total = l.area_total or d.get("area_total_m2")
        l.area_terreno = l.area_terreno or d.get("area_terreno_m2")
        l.quartos = l.quartos or d.get("quartos")
        l.vagas = l.vagas or d.get("vagas")
        for k in ("aceita_fgts", "aceita_financiamento", "aceita_parcelamento"):
            if d.get(k) is not None and getattr(l, k) is None:
                setattr(l, k, d[k])
        if d.get("pracas") and not any(p.valor for p in l.pracas):
            l.pracas = [Praca(int(p.get("numero") or 0), data_hora(p.get("data")), p.get("valor")) for p in d["pracas"]]
        if d.get("tipo"):
            l.tipo = d["tipo"]
        l.extras["via_ia"] = True

    def e_imovel(self, l: Lote) -> bool:
        if l.extras.get("nao_imovel"):
            return False
        if l.tipo == "Outros" and _NAO_IMOVEL.search(l.titulo or ""):
            return False
        if self.perfil.get("so_imoveis"):
            return True
        return bool(l.tipo != "Outros" or re.search(r"im[óo]vel|matr[íi]cula|m²|hectare|terreno", (l.titulo or "") + (l.descricao or ""), re.I))


class Feed(Conector):
    """Arquivo de lotes publicado pelo próprio leiloeiro (formato na página Para leiloeiros)."""

    nome = "feed"

    def coletar(self) -> Iterator[Lote]:
        dados = self.http.get(self.fonte["feed_url"], json_=True, cache=False)
        for x in dados.get("lotes", []):
            l = Lote(fonte=self.dominio, url=x["url"], titulo=x.get("titulo", ""), tipo=x.get("tipo", "Outros"),
                     uf=uf_de(x.get("uf")), cidade=x.get("cidade"), bairro=x.get("bairro"), endereco=x.get("endereco"),
                     area_privativa=x.get("area_privativa"), area_total=x.get("area_total"), area_terreno=x.get("area_terreno"),
                     quartos=x.get("quartos"), vagas=x.get("vagas"), avaliacao=x.get("avaliacao"),
                     modalidade=x.get("modalidade"), comitente=x.get("comitente"), processo=x.get("processo"),
                     ocupacao=x.get("ocupacao", "Não informado"), aceita_fgts=x.get("aceita_fgts"),
                     aceita_financiamento=x.get("aceita_financiamento"), aceita_parcelamento=x.get("aceita_parcelamento"),
                     fotos=x.get("fotos", []), edital_url=x.get("edital_url"), matricula_url=x.get("matricula_url"),
                     leiloeiro=dados.get("leiloeiro"), id_origem=f"{self.dominio}_{x['id']}")
            l.pracas = [Praca(int(p.get("numero", 0)), data_hora(p.get("data")), p.get("valor")) for p in x.get("pracas", [])]
            yield finalizar(l, categoria=x.get("tipo"))
