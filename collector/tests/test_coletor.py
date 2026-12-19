import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hasta import amostra, dedupe, export, normalize, util  # noqa: E402
from hasta.connectors import caixa, superbid  # noqa: E402
from hasta.connectors.generico import Generico  # noqa: E402
from hasta.extract import paginas, texto  # noqa: E402
from hasta.models import Lote, Praca  # noqa: E402

FX = Path(__file__).parent / "fixtures"


# ------------------------------------------------------------------ util
@pytest.mark.parametrize("entrada,esperado", [
    ("R$ 1.234.567,89", 1234567.89), ("R$ 76.022,00", 76022.0), ("350.000", 350000.0),
    ("110160", 110160.0), ("até 300 mil", 300000.0), ("1,5 milhão", 1500000.0), ("", None), (None, None),
])
def test_dinheiro(entrada, esperado):
    assert util.dinheiro(entrada) == esperado


def test_datas_e_areas():
    d = util.data_hora("16/12/2026 às 14h30")
    assert (d.day, d.month, d.year, d.hour, d.minute) == (16, 12, 2026, 14, 30)
    assert util.data_hora("2027-01-21T14:26").hour == 14
    assert util.area_m2("62,50 m²") == 62.5
    assert util.area_m2("300,000ha") == 3_000_000
    assert util.area_m2("2 alqueires") == 48_400
    assert util.uf_de("São Paulo") == "SP" and util.uf_de("go") == "GO"


def test_tipos_e_modalidades():
    assert normalize.tipo_imovel("terrenos-e-lotes") == "Terreno"
    assert normalize.tipo_imovel(None, "Sobrado com 02 vagas DESOCUPADO") == "Casa"
    assert normalize.tipo_imovel(None, "Fazenda c/ 1.239,7403ha") == "Rural"
    assert normalize.tipo_imovel(None, "Apartamento 130 m² (03 vagas e 01 depósito)") == "Apartamento"
    assert normalize.modalidade("Leilão SFI - Edital Único") == "Leilão SFI"
    assert normalize.modalidade("Extrajudicial") == "Extrajudicial"
    assert normalize.banco("Banco Santander Brasil S/A") == "Santander"
    assert normalize.banco("Itaú Unibanco S/A") == "Itaú"
    assert normalize.banco("Outros Comitentes") is None


# ------------------------------------------------------------------ texto
def test_pracas_de_cartao():
    t = "1º Leilão: 20/01/2027 às 14:00 – R$ 350.000,00\n2º Leilão: 27/01/2027 às 14:00 – R$ 175.000,00"
    ps = texto.pracas(t)
    assert [p["numero"] for p in ps] == [1, 2]
    assert ps[1]["valor"] == 175000 and ps[1]["data"].day == 27
    ps = texto.pracas("Praça única: 30/01/2027 15:00 – Lance mínimo R$ 410.000,00")
    assert ps[0]["numero"] == 0 and ps[0]["valor"] == 410000


def test_campos_da_pagina_do_lote():
    t = paginas.texto(paginas.sopa((FX / "lote_generico.html").read_text(encoding="utf-8")))
    c = texto.campos(t)
    assert c["processo"] == "1012345-67.2023.8.26.0114"
    assert c["matricula"] == "123456"
    assert c["avaliacao"] == 350000
    assert c["area_privativa"] == 62.5 and c["area_total"] == 88.1
    assert c["modalidade"] == "Judicial" and c["ocupacao"] == "Ocupado"
    assert "Barão de Jaguara" in c["endereco"]


# ------------------------------------------------------------------ páginas
def test_links_cartoes_paginacao():
    base = "https://exemplo.com.br/imoveis"
    doc = paginas.sopa((FX / "listagem_generica.html").read_text(encoding="utf-8"))
    lotes = paginas.links_de_lotes(doc, base)
    assert len(lotes) == 4 and all("/lote/" in u for u in lotes)
    cards = paginas.cartoes(doc, base, lotes)
    assert "R$ 520.000,00" in paginas.texto(cards[lotes[1]])
    assert "R$ 350.000,00" not in paginas.texto(cards[lotes[1]])
    assert paginas.proximas_paginas(doc, base, base) == ["https://exemplo.com.br/imoveis?pagina=2", "https://exemplo.com.br/imoveis?pagina=3"]
    assert paginas.plataforma_por_rodape(doc).startswith("Plataforma Exemplo")


class HttpFalso:
    def __init__(self, paginas_):
        self.p = paginas_
        self.pedidos = []

    def get(self, url, **kw):
        self.pedidos.append(url)
        for k, v in self.p.items():
            if url.endswith(k):
                return v
        return "<html><body></body></html>"


def test_conector_generico_ponta_a_ponta():
    http = HttpFalso({
        "/imoveis": (FX / "listagem_generica.html").read_text(encoding="utf-8"),
        "/lote/1201/apartamento-2-dormitorios-centro-campinas-sp": (FX / "lote_generico.html").read_text(encoding="utf-8"),
    })
    con = Generico(http, {"dominio": "exemplo.com.br"}, {"listagens": ["https://exemplo.com.br/imoveis"], "max_paginas": 1})
    lotes = list(con.coletar())
    assert len(lotes) == 3, [l.titulo for l in lotes]  # a caminhonete fica de fora
    apto = next(l for l in lotes if "1201" in l.url)
    assert apto.tipo == "Apartamento" and apto.cidade == "Campinas" and apto.uf == "SP"
    assert [p.valor for p in apto.pracas] == [350000, 175000]
    assert apto.processo == "1012345-67.2023.8.26.0114" and apto.edital_url.endswith("edital-1201.pdf")
    assert apto.avaliacao == 350000 and apto.modalidade == "Judicial" and apto.lat is not None
    casa = next(l for l in lotes if "1202" in l.url)
    assert casa.banco == "Santander" and casa.ocupacao == "Desocupado" and casa.modalidade == "Extrajudicial"
    assert casa.quartos == 3 and casa.area_privativa == 140


# ------------------------------------------------------------------ Superbid e Caixa
def test_superbid_oferta():
    o = json.loads((FX / "superbid_ofertas.json").read_text(encoding="utf-8"))["offers"][0]
    l = superbid.lote_da_oferta(o)
    assert l.url == "https://www.superbid.net/oferta/4967184"
    assert (l.cidade, l.uf, l.tipo) == ("Minaçu", "GO", "Terreno")
    assert l.area_terreno == 523 and l.matricula == "6780" and l.ocupacao == "Desocupado"
    assert l.pracas[0].valor == 110160 and l.pracas[0].data.day == 30
    assert l.modalidade == "Venda direta" and len(l.fotos) == 2


def test_caixa_csv_e_detalhe():
    regs = []
    for uf in ("BA", "AM", "SP"):
        regs += [r for r in caixa.ler_csv((FX / "caixa_Lista_imoveis.csv").read_bytes(), uf) if r.get("uf") == uf]
    assert len(regs) == 3
    l = caixa.lote_do_csv(regs[0])
    assert l.id_origem == "caixa_8444407753975" and l.avaliacao == 165000 and l.pracas[0].valor == 76022
    assert l.area_privativa == 56.91 and l.area_terreno == 105 and l.quartos == 2
    assert l.modalidade == "Venda online" and l.aceita_financiamento is False
    assert l.matricula_url.endswith("/editais/matricula/BA/8444407753975.pdf")
    caixa.completar_com_detalhe(l, (FX / "caixa_detalhe.html").read_text(encoding="utf-8"))
    assert l.divida_iptu == "caixa_acima_10" and l.divida_condominio == "arrematante_ate_10"
    assert l.aceita_fgts is True and l.pracas[0].data.day == 18 and l.matricula == "68655"
    sfi = caixa.lote_do_csv(regs[2])
    assert sfi.modalidade == "Leilão SFI" and sfi.vagas == 1


# ------------------------------------------------------------------ deduplicação e exportação
def test_dedupe_une_caixa_com_leiloeiro():
    a = Lote(fonte="venda-imoveis.caixa.gov.br", url="https://caixa/1", id_origem="caixa_1444402682435", titulo="Apartamento",
             uf="SP", cidade="São Paulo", pracas=[Praca(0, None, 242193)])
    b = Lote(fonte="leiloeiro.com.br", url="https://leiloeiro/77", titulo="Imóvel Caixa nº 1444402682435 – Chácara Inglesa",
             uf="SP", cidade="São Paulo", pracas=[Praca(1, datetime(2027, 1, 5), 242193)], edital_url="https://leiloeiro/edital.pdf")
    c = Lote(fonte="outro.com.br", url="https://outro/1", titulo="Casa", uf="SP", cidade="Santos")
    r = dedupe.deduplicar([a, b, c])
    assert len(r) == 2
    unido = next(x for x in r if x.cidade == "São Paulo")
    assert unido.fonte == "leiloeiro.com.br"  # o lance é no leiloeiro
    assert unido.extras["tambem_em"][0]["fonte"] == "venda-imoveis.caixa.gov.br"


def test_amostra_e_exportacao(tmp_path):
    lotes = amostra.carregar(FX / "amostra_bruta.txt")
    assert len(lotes) == 133 and all(l.lat for l in lotes)
    st = export.exportar(lotes, [], tmp_path, amostra=True)
    d = json.loads((tmp_path / "lotes.json").read_text(encoding="utf-8"))
    assert len(d["lotes"]) == 133 and all(len(x) == len(d["campos"]) for x in d["lotes"])
    assert st["ufs"] >= 20


# ---------------------------------------------------------------- LeiloJus (TJDFT) e sites em JavaScript
def test_leilojus_le_agenda_e_so_guarda_imoveis():
    from hasta.connectors.leilojus import ler_agenda, lotes_de_cartao
    html = (FX / "leilojus_agenda.html").read_text(encoding="utf-8")
    cartoes = ler_agenda(html)
    assert [c["processo"] for c in cartoes] == ["0748254-85.2023.8.07.0001", "0716929-40.2024.8.07.0007", "0707916-02.2024.8.07.0012"]
    assert cartoes[0]["imovel"] and cartoes[0]["local"] == "https://oaleiloes.com.br/"
    assert cartoes[0]["datas"][1].strftime("%d/%m/%Y %H:%M") == "16/02/2027 17:50"
    lotes = [l for c in cartoes for l in lotes_de_cartao(c)]
    assert len(lotes) == 2                      # veículos e bem já arrematado ficam de fora
    apto, casa = lotes
    assert apto.tipo == "Apartamento" and apto.uf == "DF" and apto.cidade == "Brasília"
    assert apto.avaliacao == 1250000 and apto.pracas[0].valor == 1250000 and apto.pracas[1].valor is None
    assert apto.processo == "0748254-85.2023.8.07.0001" and apto.modalidade == "Judicial"
    assert "FULANO" not in repr(apto)           # nomes das partes não são guardados
    assert casa.bairro == "Taguatinga" and casa.edital_url.endswith("/edital/123")
    assert "filtro=0716929-40.2024.8.07.0007" in casa.url


def test_spa_json_reconhece_lotes_em_api_desconhecida():
    import json
    from hasta.connectors.spa_json import achar_listas, lote_do_item
    dados = json.loads((FX / "spa_api.json").read_text(encoding="utf-8"))
    listas = achar_listas(dados)
    assert len(listas) == 1 and len(listas[0]) == 3
    perfil = {"url_lote": "https://exemplo.com.br/lote/{id}"}
    lotes = [l for l in (lote_do_item(i, "exemplo.com.br", "https://exemplo.com.br/busca", perfil) for i in listas[0]) if l]
    assert len(lotes) == 2                      # o carro fica de fora
    apto, terreno = lotes
    assert apto.url == "https://exemplo.com.br/lote/101" and apto.cidade == "Curitiba" and apto.uf == "PR"
    assert apto.bairro == "Centro" and apto.avaliacao == 250000 and apto.pracas[0].valor == 150000
    assert apto.fotos == ["https://exemplo.com.br/img/101.jpg"] and apto.area_privativa == 68.5
    assert terreno.tipo == "Terreno" and terreno.cidade == "Londrina" and terreno.pracas[0].valor == 80000


def test_descoberta_acha_leiloeiros_na_pagina_do_tribunal():
    from hasta.validar import descobrir

    class HttpFalso:
        paginas = {
            "https://www.trt5.jus.br/execucoes-leiloes/leiloes":
                '<a href="https://www.nordesteleiloes.com.br/">Nordeste Leilões</a> <a href="http://jdleiloes.com.br">JD</a>'
                '<a href="https://www.facebook.com/trt5">fb</a> <a href="/execucoes-leiloes/leiloeiros-credenciados">Leiloeiros</a>'
                '<a href="/servicos/ouvidoria">Ouvidoria</a> <a href="https://www.gov.br/x">gov</a>',
            "https://www.trt5.jus.br/execucoes-leiloes/leiloeiros-credenciados":
                '<a href="https://patiorochaleiloes.com.br/leilao/1">Pátio Rocha</a> <a href="https://www.hastaleiloes.com.br">Hasta</a>',
        }

        def get(self, url):
            return self.paginas[url]

    achados = descobrir({"url_inicial": "https://www.trt5.jus.br/execucoes-leiloes/leiloes"}, http=HttpFalso())
    assert achados == {"nordesteleiloes.com.br", "jdleiloes.com.br", "patiorochaleiloes.com.br", "hastaleiloes.com.br"}


def test_robots_entende_curingas():
    from protego import Protego
    from hasta.http import ROBO
    rp = Protego.parse("User-agent: *\nDisallow: /*?pagina=\nDisallow: /ajax-lote*\nCrawl-delay: 3\n")
    assert not rp.can_fetch("https://x.com.br/imoveis?pagina=2", ROBO)
    assert not rp.can_fetch("https://x.com.br/ajax-lote?id=1", ROBO)
    assert rp.can_fetch("https://x.com.br/imoveis/sp", ROBO)
    assert rp.crawl_delay(ROBO) == 3
