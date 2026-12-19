# Hasta Vista

Buscador de leilões de imóveis de todo o Brasil. Junta, numa lista só, a Caixa, os bancos, o governo (PGFN, SPU/VendasGov), a Justiça Federal e os sites de leiloeiros oficiais. O visual segue o do Leilão Aqui. Os filtros somam os do Leilão Aqui com os do Leilão Imóvel.

O diferencial está nas fontes. O ponto de partida é a lista oficial de leiloeiros das Juntas Comerciais (as duas abas da planilha `Leiloeiros_Oficiais_Brasil.xlsx`), e não só os sites que os agregadores já acompanham.

| | |
|---|---|
| Fontes no registro | **1.079** |
| Sites de leiloeiros da planilha | **895** (330 já entre as fontes do Leilão Aqui; **565 novos**) |
| Sites do Leilão Aqui que não estavam na planilha (acrescentados) | **92** |
| Bancos, governo e plataformas (curadoria, incluindo a planilha de bancos e órgãos) | **33** |
| Tribunais (TJDFT, Exe-PJe dos 24 TRTs, páginas de leilão dos TJs e TRFs) | **66** fontes de 57 tribunais |

O detalhe está em `sources/cobertura.md` e a lista completa em `sources/registry.csv`, que abre no Excel. A lista de fontes **não aparece no site** (decisão do dono do projeto): o site mostra só os totais. A planilha original fica em `sources/planilha/`. Ela traz telefones e e-mails, por isso está no `.gitignore`: não suba para um repositório público.

---

## O que tem aqui

```
web/                 o site (HTML + JS sem etapa de build); lê web/data/*.json
collector/           o coletor em Python
  hasta/connectors/  caixa.py (CSV oficial por UF) · superbid.py (API pública) ·
                     generico.py (cauda longa + IA opcional + feed de leiloeiros)
  hasta/extract/     leitura de páginas: links de lotes, cartões, praças, valores, JSON-LD
  hasta/dedupe.py    junta o mesmo imóvel visto em mais de uma fonte
  hasta/pipeline.py  coleta → consolidação → arquivos do site
  tests/             testes com dados reais coletados em 18/12/2026
sources/
  registry.csv       todas as fontes, com origem, UFs, leiloeiros e situação
  curadoria.csv      bancos, governo, tribunais e plataformas
  perfis/*.json      ajustes por site (listagem, paginação, conector)
  ref/               listas de referência (Leilão Aqui, Leilão Imóvel) de 18/12/2026
.github/workflows/   coleta diária, validação semanal das fontes, testes
```

### O site
- **Busca** com todos os filtros dos dois concorrentes:
  - localização por UF, cidade e bairro;
  - tipo, modalidade, preço, desconto (atalhos e faixa livre), data do leilão (atalhos e "encerra até") e data de inclusão;
  - ocupação, quartos, vagas e área;
  - financiamento, parcelamento, FGTS, matrícula e edital;
  - regras de dívida da Caixa (tributos e condomínio, "Caixa paga acima de 10%", "em disputa");
  - mostrar ou ocultar banco, leiloeiro ou fonte, e mostrar encerrados ou descartados.
- **Contagem por opção** em cada filtro, 10 ordenações, grade ou lista e atalhos rápidos.
- **Busca em linguagem natural**, como "apartamento 2 quartos em Campinas até 300 mil".
- **Mapa** que funciona até sem internet de mapas e **página do imóvel**: praças, documentos, regra de dívidas, parecidos na cidade e **custo total da compra** (comissão, ITBI, registro, dívidas e reforma).
- **Favoritos, imóveis descartados, buscas salvas** (mostram o que entrou de novo), **compartilhar** e **planilha** dos resultados.
- Páginas **Fontes** (as 999, com filtros), **Calculadora**, **Para leiloeiros** (formato de feed) e **Como funciona**.

### O coletor
| Conector | Fontes | Como lê |
|---|---|---|
| `caixa` | Caixa (todo o estoque) | CSV oficial por UF + página de detalhe (FGTS, financiamento, regra de dívidas, data). **Exige IP do Brasil.** |
| `superbid` | superbid.net e white-labels Superbid Exchange | API pública `offer-query.superbid.net`, com fotos, coordenadas, anexos e características |
| `generico` | os outros ~980 sites | acha a listagem de imóveis, reconhece os links de lote pelo formato, lê o cartão, abre a página do lote, usa JSON-LD e regras de texto. Com `ANTHROPIC_API_KEY`, usa IA nos sites difíceis. Abre sites feitos só em JavaScript com navegador (Playwright). |
| `feed` | leiloeiros que publicarem um arquivo de lotes | JSON no formato da página "Para leiloeiros" |
| `leilojus` | agenda oficial do TJDFT (LeiloJus) | abre cada página da agenda no navegador e transforma cada bem imóvel em lote (processo, vara, leiloeiro, avaliação, datas das hastas). Não guarda os nomes das partes. |
| `spa_json` | sites feitos em JavaScript (Santander Imóveis, Inter, vitrine Bradesco, Sold) | abre a página no navegador, captura as respostas JSON da API do site e reconhece os lotes pelos nomes dos campos. Registra a API usada, para virar conector direto. |
| `exe_pje` | consulta pública de leilões do Exe-PJe nos 24 TRTs | mesmo método do `spa_json`. **Exige IP do Brasil** (o PJe recusa acessos de fora). |
| `descoberta` | páginas de leilão dos tribunais | não traz lotes: procura nelas os sites dos leiloeiros credenciados e os acrescenta ao registro (`python -m hasta descobrir`). |

Depois da coleta, a **deduplicação** junta o mesmo imóvel visto em mais de uma fonte. Exemplos: o número do imóvel Caixa citado no site do leiloeiro, ou o mesmo endereço com número. O link principal fica sendo o de quem conduz o lance. O **estado** guarda a data de inclusão e o histórico de valores de cada lote.

### Como os concorrentes coletam (e o que copiamos da ideia)
- Os IDs públicos do Leilão Aqui mostram que ele lê a Caixa (`caixa_<número>`). Mostram também que tem conectores por **plataforma** de leiloeiro (`soleon_<site>_<id>`, `suaplataformadeleilao_<site>_<id>`) e alguns dedicados (`frazaoleiloes_<id>`). Muitos leiloeiros usam o mesmo sistema "de prateleira", e um conector por sistema cobre dezenas de sites.
- O Leilão Imóvel diz ter "+1006 leiloeiros e bancos" e parceiros que enviam lotes (por exemplo, a plataforma Leilões Judiciais, usada por vários leiloeiros).
- O Hasta Vista faz o mesmo e soma três coisas. Parte da lista oficial das Juntas. O **validador semanal** detecta a plataforma de cada site e agrupa (`python -m hasta validar`), mostrando onde um conector novo rende mais. A **IA** e o **feed** cobrem a cauda longa.
- **Não copiamos a base de dados dos concorrentes.** Usamos só a lista pública de *quais sites* eles acompanham, para descobrir fontes. Os imóveis vêm sempre da origem.

---

## Colocar no ar (passo a passo)

1. **Repositório.** Crie um repositório no GitHub (por exemplo, `hasta-vista`) e envie esta pasta inteira.
2. **Onde publicar o site** (escolha um):
   - **GitHub Pages:** Settings → Pages → Source: *GitHub Actions*. É grátis em repositório público; em privado, exige plano pago.
   - **Cloudflare Pages:** é grátis com repositório privado. Crie o projeto `hasta-vista` no Cloudflare. No GitHub, crie a variável `USAR_CLOUDFLARE = true` e os secrets `CLOUDFLARE_API_TOKEN` e `CLOUDFLARE_ACCOUNT_ID`.
3. **IA (opcional, recomendada para a cauda longa).** Crie o secret `ANTHROPIC_API_KEY`. O limite padrão é 150 páginas por parte por dia (`HV_LIMITE_IA`). Há cache: a mesma página não é paga duas vezes.
4. **Caixa (precisa de IP brasileiro).** O site da Caixa recusa acessos de fora do Brasil, e os servidores do GitHub ficam nos EUA. Escolha uma opção:
   - **Servidor no Brasil (recomendado):** uma VM Ubuntu em São Paulo. Grátis na Oracle Cloud *Always Free* (região São Paulo), ou cerca de R$ 30 a 50 por mês em qualquer provedor com data center em São Paulo. Na VM, rode `infra/runner-brasil.sh` com a URL do repositório e o token de Settings → Actions → Runners → *New self-hosted runner*. O script instala tudo e deixa o runner `brasil` ligado. No repositório, crie a variável `TEM_RUNNER_BRASIL = true`. Esse servidor também coleta o Exe-PJe dos TRTs, a Terracap e os outros sites que recusam acesso de fora do Brasil.
   - **Seu próprio computador** como runner `brasil`. A coleta da Caixa só roda quando ele estiver ligado.
   - **Proxy brasileiro pago:** secret `HV_PROXY_BR` (`http://usuario:senha@host:porta`), usado pelo runner `brasil`.
   - **Custo dos minutos do GitHub:** em repositório **público**, as 8 partes da coleta nos servidores do GitHub são grátis. Em repositório **privado**, a cota grátis acaba em poucos dias. Nesse caso, rode **toda** a coleta no servidor brasileiro: crie também a variável `COLETA_NO_BRASIL = true`. O GitHub fica só com a consolidação e a publicação, que levam poucos minutos.
5. **Primeira coleta.** Actions → *Validar fontes* → *Run workflow* com "todas": ele procura leiloeiros nas páginas dos tribunais e classifica os sites novos. Depois, Actions → *Coleta diária* → *Run workflow*.
6. **Domínio.** Registre `hastavista.com.br` (registro.br) e aponte para o Pages ou o Cloudflare.
7. Em `web/app.js`, preencha `CONFIG.contato` com o e-mail público de contato.

A coleta roda todo dia às 06h17 (Brasília). Ela publica o site e atualiza `sources/registry.csv` com a situação de cada fonte: ativa, sem lotes, bloqueada ou com erro.

## Rodar no seu computador

```bash
cd collector
pip install -r requirements.txt
python -m playwright install chromium          # só para sites feitos em JavaScript
python -m pytest -q                            # testes
python -m hasta fontes --planilha ../sources/planilha/Leiloeiros_Oficiais_Brasil.xlsx   # remonta o registro
python -m hasta validar --limite 50            # visita 50 sites "a validar"
python -m hasta coletar --fontes superbid.net,megaleiloes.com.br
python -m hasta coletar --conector caixa       # (no Brasil)
python -m hasta consolidar                     # gera web/data/*.json
cd ../web && python -m http.server 8000        # abra http://localhost:8000
```

## Ajustar uma fonte

Crie `sources/perfis/<dominio>.json`:

```json
{
  "conector": "generico",
  "listagens": ["https://www.exemplo.com.br/imoveis"],
  "param_pagina": "pagina",
  "padrao_lote": "/lote/\\d+/",
  "max_paginas": 20,
  "renderizar": false,
  "so_imoveis": true
}
```

Para um white-label Superbid Exchange com portal próprio: `{"conector": "superbid", "portal_id": N, "url_lote": "https://site/oferta/{id}"}`.

## Cuidados

- **Ritmo e regras dos sites.** Respeitamos o `robots.txt` (com curingas e `Crawl-delay`, via Protego), inclusive nas chamadas que a página faz quando aberta no navegador. Fazemos 1 pedido a cada 1,5 s por site e o robô se identifica (`HastaVistaBot`). Não contornamos verificações anti-robô (como a do Cloudflare): essas fontes ficam como `bloqueada` no registro, e o caminho é a parceria (feed) ou o leiloeiro liberar o robô.
- **Casos conhecidos.** O Portal Zuk proíbe no `robots.txt` o endereço que carrega a lista completa (`/ajax-lote*`), por isso entram só os imóveis da primeira página. A Leilões Judiciais proíbe a paginação (`?pagina=`); lemos a primeira página de cada UF e de cada tipo de imóvel, o que o `robots.txt` permite. Os sites da plataforma vLance (Álvaro, Deonízia e outros) são clientes da Leilões Judiciais e chegam por ela.
- **Dados pessoais (LGPD).** O site mostra dados do imóvel, valores, datas, comitente e nº do processo. Não guardamos nem exibimos nomes de devedores ou executados. Os nomes de leiloeiros vêm da lista pública das Juntas Comerciais.
- **Aviso ao usuário.** O Hasta Vista não conduz leilões nem recebe lances ou pagamentos. O edital da origem é o que vale. O desconto é calculado sobre a avaliação ou sobre o 1º leilão, não sobre o valor de mercado.
- **Termos de uso.** Alguns sites proíbem coleta automatizada nos termos de uso. Vale uma revisão jurídica da lista de fontes antes do lançamento comercial.

## Tribunais

O levantamento está em `sources/tribunais.csv` (57 tribunais: 27 TJs, 24 TRTs e 6 TRFs), com a página de leilões de cada um, o tipo de informação publicada e o que já foi verificado.

- **TJDFT:** o LeiloJus publica a agenda de todos os leilões judiciais do tribunal, bem a bem. Já é fonte, com conector próprio.
- **TRTs:** todos usam o Exe-PJe, sistema nacional da Justiça do Trabalho que tem uma consulta pública de leilões (`/exe-pje/consulta-publica/leilao-judicial`). Os 24 entram como fonte, coletados pela máquina no Brasil. Vários TRTs também publicam calendários e listas de leiloeiros credenciados (TRT3, 5, 6, 7, 11, 14, 15 e 16 verificados).
- **TJs e TRFs:** quase sempre publicam a lista de leiloeiros credenciados, e os lotes ficam nos sites desses leiloeiros. A descoberta semanal lê essas páginas e acrescenta ao registro os leiloeiros que ainda não estão lá. Exceções com portal próprio: TJAM (`leiloes.tjam.jus.br`) e a Justiça Federal de SP (CEHAS, editais por hasta).

## Próximos passos sugeridos

1. Conectores por plataforma para **Soleon** e **Sua Plataforma de Leilão**, as duas usadas por muitos leiloeiros segundo os IDs do Leilão Aqui. O relatório do validador mostra quantos sites cada uma cobre.
2. **Portal Zuk:** ler a API do botão "Carregar mais" (771 imóveis). **Vitrines** do Bradesco, Itaú e Banco do Brasil.
3. **Editais da Justiça Federal** (CEHAS/SP em PDF). Para os TRTs, trocar a captura do Exe-PJe por chamadas diretas à API, que o conector registra na primeira coleta feita no Brasil.
4. **Contas de usuário com alertas por e-mail**, por exemplo com Supabase e Resend.
5. **Resultados de leilões.** O estado já guarda o histórico de valores. Falta mostrar "vendido por" depois do encerramento.
6. **Leitura da matrícula com IA**, como o Leilão Aqui oferece.

Créditos de dados: municípios do IBGE via `kelvins/municipios-brasileiros` (MIT) e contornos do mapa de `svg-maps/brazil` (CC BY 4.0).
