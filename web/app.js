/* Hasta Vista — app do site (sem build). Lê data/lotes.json, data/fontes.json e data/stats.json. */
{
const CONFIG = {
  contato: "",                // e-mail público de contato (preencha antes de publicar)
  porPagina: 24,
};

// ------------------------------------------------------------------ utilidades
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const norm = s => String(s ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/'/g, "").replace(/[^a-z0-9]+/g, " ").trim();
const nf0 = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
const nf2 = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 });
const brl = v => v == null ? "—" : "R$ " + nf0.format(Math.round(v));
const brlC = v => v == null ? "—" : v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const pct = v => v == null ? "—" : Math.round(v * 100) + "%";
const area = v => v == null ? null : (v >= 100000 ? nf2.format(v / 10000) + " ha" : nf2.format(v) + " m²");
const plural = (n, s, p) => `${nf0.format(n)} ${n === 1 ? s : (p || s + "s")}`;
const DIA = 86400000;
const hoje0 = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d; };
const dataBR = d => d ? d.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric", timeZone: "America/Sao_Paulo" }) : "—";
const horaBR = d => d ? d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", timeZone: "America/Sao_Paulo" }).replace(":00", "h").replace(":", "h") : "";
const diaMes = d => d.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit", timeZone: "America/Sao_Paulo" });
const ler = (k, padrao) => { try { const v = localStorage.getItem("hv:" + k); return v ? JSON.parse(v) : padrao; } catch { return padrao; } };
const gravar = (k, v) => { try { localStorage.setItem("hv:" + k, JSON.stringify(v)); } catch {} };
function torrada(msg) {
  const t = document.createElement("div"); t.className = "torrada"; t.textContent = msg; document.body.append(t);
  setTimeout(() => t.remove(), 2600);
}
async function copiar(texto, msg = "Copiado") {
  try { await navigator.clipboard.writeText(texto); torrada(msg); }
  catch { dialogo("Copie o texto abaixo", `<textarea readonly>${esc(texto)}</textarea>`); }
}
function dialogo(titulo, html) {
  const d = document.createElement("div"); d.className = "dialogo";
  d.innerHTML = `<div class="cartao"><h3>${esc(titulo)}</h3><div style="margin:14px 0">${html}</div><button class="botao">Fechar</button></div>`;
  d.addEventListener("click", e => { if (e.target === d || e.target.matches(".botao")) d.remove(); });
  document.body.append(d); $("textarea", d)?.select();
}
const ICONE = {
  casa: `<svg width="46" height="46" viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="M8 40h32M12 40V22l12-10 12 10v18"/><path d="M21 40v-9h6v9"/><circle cx="36" cy="12" r="4"/><path d="M36 16v4"/></svg>`,
  coracao: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/></svg>`,
  coracaoCheio: `<svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/></svg>`,
  lixo: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></svg>`,
  sai: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M7 17 17 7M9 7h8v8"/></svg>`,
};

// ------------------------------------------------------------------ dados
const HV = { lotes: [], porId: new Map(), meta: null, stats: null, fontes: null, cidades: [] };
const favs = new Set(ler("favs", []));
const ocultos = new Set(ler("ocultos", []));

async function baixarJSON(url, aoProgresso) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(url + " → " + r.status);
  if (!r.body || !aoProgresso) return r.json();
  const leitor = r.body.getReader(); const partes = []; let n = 0;
  for (;;) { const { done, value } = await leitor.read(); if (done) break; partes.push(value); n += value.length; aoProgresso(n); }
  const tudo = new Uint8Array(n); let o = 0; for (const p of partes) { tudo.set(p, o); o += p.length; }
  return JSON.parse(new TextDecoder().decode(tudo));
}

function decodificar(d) {
  const C = d.campos, T = d.tabelas || {};
  return d.lotes.map(r => {
    const o = {}; C.forEach((c, i) => o[c] = r[i]);
    for (const c in T) if (o[c] != null) o[c] = T[c][o[c]];
    o.tipo = d.tipos[o.tipo];
    o.modalidade = o.modalidade == null ? null : d.modalidades[o.modalidade];
    o.ocupacao = d.ocupacao[o.ocupacao] || "Não informado";
    const f = d.fontes[o.fonte]; o.fonteDom = f.dominio; o.fonteNome = f.nome;
    if (o.url && o.url[0] === "~") o.url = "https://www." + f.dominio + o.url.slice(1);
    else if (o.url && o.url[0] === "^") o.url = "https://" + f.dominio + o.url.slice(1);
    o.pracas = (o.pracas || []).map(([n, m, v]) => ({ n, data: m == null ? null : new Date(m * 60000), valor: v }));
    o.incluidoEm = o.incluido == null ? null : new Date(o.incluido * DIA);
    o.vendedor = o.banco || (o.comitente && !/^outros/i.test(o.comitente) ? o.comitente : null) || o.fonteNome;
    o.busca = norm([o.titulo, o.endereco, o.bairro, o.cidade, o.uf, o.tipo, o.comitente, o.fonteNome, o.processo].join(" "));
    return o;
  });
}

// Campos que dependem da hora atual (status, praça corrente, desconto).
function derivar(o, agora) {
  const comData = o.pracas.filter(p => p.data);
  const futuras = comData.filter(p => p.data >= agora).sort((a, b) => a.data - b.data);
  o.prox = futuras[0] || (comData.length ? null : o.pracas[0] || null);
  o.encerrado = comData.length > 0 && futuras.length === 0;
  o.fim = comData.length ? new Date(Math.max(...comData.map(p => +p.data))) : null;
  const valores = o.pracas.map(p => p.valor).filter(Boolean);
  o.lance = o.prox?.valor ?? (o.encerrado ? o.pracas.at(-1)?.valor : null) ?? (valores.length ? Math.min(...valores) : null);
  const p1 = o.pracas.find(p => p.n === 1)?.valor;
  if (o.avaliacao && o.lance) { o.desconto = 1 - o.lance / o.avaliacao; o.baseDesc = "da avaliação"; }
  else if (p1 && o.lance && p1 > o.lance) { o.desconto = 1 - o.lance / p1; o.baseDesc = "do 1º leilão"; }
  else { o.desconto = null; o.baseDesc = null; }
  if (o.desconto != null && o.desconto < 0) o.desconto = null;
}

// ------------------------------------------------------------------ filtros
const F0 = {
  texto: "", ufs: [], cidades: [], bairros: [], tipos: [], modalidades: [], precoMin: "", precoMax: "",
  descMin: 0, descMax: 100, data: "qualquer", encerraAte: "", incluidoDesde: "", ocupacao: "todos",
  quartos: 0, vagas: 0, areaMin: "", areaMax: "", financ: false, parcel: false, fgts: false,
  matricula: false, edital: false, caixaDiv10: false, caixaDisputa: false, caixaIptu: [], caixaCond: [],
  bancosSo: [], bancosOcultar: [], fontes: [], encerrados: false, descartados: false,
};
let F = { ...F0, ...ler("filtros", {}) };
let ordem = ler("ordem", "encerra");
let visao = ler("visao", "grade");
let pagina = 1;

const filtrosAtivos = () => Object.keys(F0).filter(k => JSON.stringify(F[k]) !== JSON.stringify(F0[k]));
function salvarFiltros() { gravar("filtros", F); gravar("ordem", ordem); gravar("visao", visao); window.claude?.hot?.snapshot?.(() => ({ F, ordem, visao })); }

function passa(o, agora, ignorar) {
  const n = k => k !== ignorar;
  if (!F.encerrados && o.encerrado) return false;
  if (!F.descartados && ocultos.has(o.id)) return false;
  if (n("ufs") && F.ufs.length && !F.ufs.includes(o.uf)) return false;
  if (n("cidades") && F.cidades.length && !F.cidades.includes(o.cidade + "/" + o.uf)) return false;
  if (F.bairros.length && !F.bairros.includes(o.bairro)) return false;
  if (n("tipos") && F.tipos.length && !F.tipos.includes(o.tipo)) return false;
  if (n("modalidades") && F.modalidades.length && !F.modalidades.includes(o.modalidade || "Não informada")) return false;
  if (F.precoMin !== "" && !(o.lance >= +F.precoMin)) return false;
  if (F.precoMax !== "" && !(o.lance <= +F.precoMax)) return false;
  if (F.descMin > 0 || F.descMax < 100) {
    if (o.desconto == null) return false;
    const d = o.desconto * 100; if (d < F.descMin || d > F.descMax) return false;
  }
  if (F.data !== "qualquer") {
    if (!o.prox?.data) return false;
    if ((o.prox.data - agora) / DIA > +F.data) return false;
  }
  if (F.encerraAte && !(o.prox?.data && o.prox.data <= new Date(F.encerraAte + "T23:59:59-03:00"))) return false;
  if (F.incluidoDesde && !(o.incluidoEm && o.incluidoEm >= new Date(F.incluidoDesde + "T00:00:00-03:00"))) return false;
  if (F.ocupacao !== "todos" && o.ocupacao !== F.ocupacao) return false;
  if (F.quartos && !(o.quartos >= F.quartos)) return false;
  if (F.vagas && !(o.vagas >= F.vagas)) return false;
  if (F.areaMin !== "" && !(o.area >= +F.areaMin)) return false;
  if (F.areaMax !== "" && !(o.area <= +F.areaMax)) return false;
  if (F.fgts && !(o.flags & 1)) return false;
  if (F.financ && !(o.flags & 2)) return false;
  if (F.parcel && !(o.flags & 4)) return false;
  if (F.matricula && !(o.flags & 8)) return false;
  if (F.edital && !(o.flags & 16)) return false;
  if (F.caixaDisputa && !(o.flags & 64)) return false;
  if (F.caixaDiv10 && !(o.banco === "Caixa" && /acima_10/.test(o.div_iptu || ""))) return false;
  if (F.caixaIptu.length && !(o.banco === "Caixa" && F.caixaIptu.includes(o.div_iptu))) return false;
  if (F.caixaCond.length && !(o.banco === "Caixa" && F.caixaCond.includes(o.div_cond))) return false;
  if (n("bancos") && F.bancosSo.length && !F.bancosSo.includes(o.banco)) return false;
  if (F.bancosOcultar.length && F.bancosOcultar.includes(o.banco)) return false;
  if (n("fontes") && F.fontes.length && !F.fontes.includes(o.fonteDom)) return false;
  if (F.texto) { for (const t of norm(F.texto).split(" ")) if (t && !o.busca.includes(t)) return false; }
  return true;
}

const ORDENS = {
  encerra: ["Encerra primeiro", (a, b) => (a.prox?.data ?? 9e15) - (b.prox?.data ?? 9e15)],
  encerra_ultimo: ["Encerra por último", (a, b) => (b.prox?.data ?? 0) - (a.prox?.data ?? 0)],
  preco_asc: ["Menor preço", (a, b) => (a.lance ?? 9e15) - (b.lance ?? 9e15)],
  preco_desc: ["Maior preço", (a, b) => (b.lance ?? 0) - (a.lance ?? 0)],
  desc_desc: ["Maior desconto", (a, b) => (b.desconto ?? -1) - (a.desconto ?? -1)],
  desc_asc: ["Menor desconto", (a, b) => (a.desconto ?? 9) - (b.desconto ?? 9)],
  novos: ["Inclusão mais recente", (a, b) => (b.incluido ?? 0) - (a.incluido ?? 0)],
  antigos: ["Inclusão mais antiga", (a, b) => (a.incluido ?? 9e9) - (b.incluido ?? 9e9)],
  area_desc: ["Maior área", (a, b) => (b.area ?? 0) - (a.area ?? 0)],
  m2_asc: ["Menor preço por m²", (a, b) => ((a.lance && a.area) ? a.lance / a.area : 9e15) - ((b.lance && b.area) ? b.lance / b.area : 9e15)],
};

function resultados() {
  const agora = new Date();
  HV.lotes.forEach(o => derivar(o, agora));
  const lista = HV.lotes.filter(o => passa(o, agora));
  lista.sort(ORDENS[ordem]?.[1] || ORDENS.encerra[1]);
  return { lista, agora };
}
function facetas(campo, chaveDe, agora) {
  const c = new Map();
  for (const o of HV.lotes) if (passa(o, agora, campo)) { const k = chaveDe(o); if (k != null) c.set(k, (c.get(k) || 0) + 1); }
  return c;
}

// ------------------------------------------------------------------ busca em linguagem natural
const TIPO_PALAVRAS = [
  [/\b(apartamentos?|aptos?|cobertura|flat|kitnet|studio)\b/, "Apartamento"], [/\b(casas?|sobrados?)\b/, "Casa"],
  [/\b(terrenos?|lotes?)\b/, "Terreno"], [/\b(sala|salas|loja|lojas|comercial|comerciais|escritorio)\b/, "Comercial"],
  [/\b(galpao|galpoes|armazem|industrial)\b/, "Galpão"], [/\b(fazenda|fazendas|sitio|sitios|chacara|chacaras|rural|rurais)\b/, "Rural"],
  [/\b(garagem|vaga de garagem|box)\b/, "Garagem/Box"], [/\b(predio|predios)\b/, "Prédio"],
];
function valorFalado(s) {
  const m = s.match(/(\d+(?:[.,]\d+)?)\s*(milhoes|milhao|mil|mi|k)?/);
  if (!m) return null;
  let v = parseFloat(m[1].replace(/\./g, "").replace(",", "."));
  if (/^mi(lhao|lhoes)?$/.test(m[2] || "")) v *= 1e6; else if (/^(mil|k)$/.test(m[2] || "")) v *= 1000;
  else if (v < 10000 && /\d[.,]\d{3}/.test(m[1]) === false && v < 1000) v *= 1000;
  return v;
}
function interpretar(txt) {
  const t = " " + norm(txt) + " "; const f = {}; let resto = t;
  for (const [rx, tipo] of TIPO_PALAVRAS) if (rx.test(t)) { (f.tipos ||= []).push(tipo); resto = resto.replace(rx, " "); }
  let m;
  if ((m = t.match(/(\d)\s*\+?\s*(quartos?|dorm\w*|qtos?|suites?)/))) { f.quartos = Math.min(4, +m[1]); resto = resto.replace(m[0], " "); }
  if ((m = t.match(/(\d)\s*\+?\s*vagas?/))) { f.vagas = Math.min(3, +m[1]); resto = resto.replace(m[0], " "); }
  if ((m = t.match(/(ate|max(imo)?|abaixo de|menos de)\s+r?\s*\$?\s*([\d.,]+\s*(milhoes|milhao|mil|mi|k)?)/))) { f.precoMax = valorFalado(m[3]); resto = resto.replace(m[0], " "); }
  if ((m = t.match(/(acima de|a partir de|mais de|min(imo)?)\s+r?\s*\$?\s*([\d.,]+\s*(milhoes|milhao|mil|mi|k)?)/))) { f.precoMin = valorFalado(m[3]); resto = resto.replace(m[0], " "); }
  if ((m = t.match(/(\d{2})\s*%?\s*(?:de )?desconto/) || t.match(/desconto\s*(?:de|acima de)?\s*(\d{2})/))) f.descMin = +m[1];
  if (/\bdesocupad/.test(t)) f.ocupacao = "Desocupado"; else if (/\bocupad/.test(t)) f.ocupacao = "Ocupado";
  if (/financ/.test(t)) f.financ = true;
  if (/\bfgts\b/.test(t)) f.fgts = true;
  if (/parcel/.test(t)) f.parcel = true;
  if (/extrajudicia/.test(t)) f.modalidades = ["Extrajudicial"]; else if (/\bjudicia/.test(t)) f.modalidades = ["Judicial"];
  if (/venda direta/.test(t)) f.modalidades = ["Venda direta", "Venda direta online"];
  for (const b of ["caixa", "itau", "santander", "bradesco", "banco do brasil"]) if (t.includes(" " + b + " ")) f.bancosSo = [{ caixa: "Caixa", itau: "Itaú", santander: "Santander", bradesco: "Bradesco", "banco do brasil": "Banco do Brasil" }[b]];
  let melhor = null;
  for (const c of HV.cidades) if (resto.includes(" " + c.chave + " ") && (!melhor || c.chave.length > melhor.chave.length)) melhor = c;
  if (melhor) f.cidades = [melhor.cidade + "/" + melhor.uf];
  else for (const [uf, nome] of Object.entries(UF_NOMES)) if (resto.includes(" " + norm(nome) + " ") || new RegExp(` (em|no|na|de) ${uf.toLowerCase()} `).test(resto)) { (f.ufs ||= []).push(uf); }
  return f;
}
const UF_NOMES = { AC: "Acre", AL: "Alagoas", AP: "Amapá", AM: "Amazonas", BA: "Bahia", CE: "Ceará", DF: "Distrito Federal", ES: "Espírito Santo", GO: "Goiás", MA: "Maranhão", MT: "Mato Grosso", MS: "Mato Grosso do Sul", MG: "Minas Gerais", PA: "Pará", PB: "Paraíba", PR: "Paraná", PE: "Pernambuco", PI: "Piauí", RJ: "Rio de Janeiro", RN: "Rio Grande do Norte", RS: "Rio Grande do Sul", RO: "Rondônia", RR: "Roraima", SC: "Santa Catarina", SP: "São Paulo", SE: "Sergipe", TO: "Tocantins" };

// ------------------------------------------------------------------ cartão
function faixa(o, agora) {
  if (o.encerrado) return ["fim", `Encerrado em ${dataBR(o.fim)}`];
  const p = o.prox;
  if (!p?.data) return ["", o.modalidade?.startsWith("Venda") ? "Venda direta · proposta a qualquer momento" : "Data no site do leiloeiro"];
  const dias = Math.floor((new Date(p.data).setHours(0, 0, 0, 0) - hoje0()) / DIA);
  const praca = p.n === 2 ? "2º leilão · " : p.n === 1 && o.pracas.some(x => x.n === 2) ? "1º leilão · " : "";
  if (dias <= 0) return ["urgente", `${praca}Encerra hoje às ${horaBR(p.data)}`];
  if (dias === 1) return ["urgente", `${praca}Encerra amanhã às ${horaBR(p.data)}`];
  if (dias < 7) return ["", `${praca}Encerra em ${dias} dias`];
  return ["", `${praca}Encerra em ${diaMes(p.data)}`];
}
function cartao(o, agora) {
  const [cls, txt] = faixa(o, agora);
  const fav = favs.has(o.id);
  const det = [area(o.area), o.quartos ? plural(o.quartos, "quarto") : null, o.vagas ? plural(o.vagas, "vaga") : null].filter(Boolean).join(" · ");
  const tags = [o.ocupacao !== "Não informado" ? o.ocupacao : null, o.flags & 1 ? "Aceita FGTS" : o.flags & 32 ? "Não aceita FGTS" : null,
    o.flags & 2 ? "Financiamento" : null, o.flags & 4 ? "Parcelamento" : null, o.modalidade].filter(Boolean);
  return `<article class="lote" data-id="${esc(o.id)}">
    <div class="faixa ${cls}">${esc(txt)}</div>
    <div class="foto">${o.foto ? `<img src="${esc(o.foto)}" alt="" loading="lazy" onerror="this.remove()">` : ""}
      <div class="sem">${ICONE.casa}<span>Foto no site de origem</span></div>
      ${o.modalidade ? `<span class="selo">${esc(o.modalidade)}</span>` : ""}
      <span class="vend" title="Vendedor">${esc(o.vendedor)}</span>
      <div class="acoes-foto">
        <button class="redondo" data-acao="fav" aria-pressed="${fav}" aria-label="${fav ? "Tirar dos favoritos" : "Salvar nos favoritos"}">${fav ? ICONE.coracaoCheio : ICONE.coracao}</button>
        <button class="redondo" data-acao="ocultar" aria-label="${ocultos.has(o.id) ? "Voltar a mostrar" : "Descartar este imóvel"}" title="Descartar">${ICONE.lixo}</button>
      </div>
    </div>
    <div class="corpo">
      <div><div class="linha-tipo">${esc(o.tipo)}${o.bairro ? " · " + esc(o.bairro) : ""}</div>
        <h3><a href="#imovel-${esc(o.id)}">${esc(o.cidade || "Cidade não informada")}${o.uf ? ", " + esc(o.uf) : ""}</a></h3>
        <div class="end" title="${esc(o.endereco || o.titulo)}">${esc(o.endereco || o.titulo)}</div>
        ${det ? `<div class="peq" style="margin-top:4px">${esc(det)}</div>` : ""}</div>
      <div class="preco"><div><small>${o.encerrado ? "Último lance mínimo" : "Lance mínimo"}</small><b>${brl(o.lance)}</b></div>
        ${o.desconto != null ? `<div class="desc"><strong>−${pct(o.desconto)}</strong><span>${esc(o.baseDesc)}</span></div>` : ""}</div>
      <dl>
        <div><dt>${o.prox?.data ? "Encerra" : "Praças"}</dt><dd>${o.prox?.data ? dataBR(o.prox.data) + " · " + horaBR(o.prox.data) : esc(o.pracas.length ? plural(o.pracas.length, "praça") : "—")}</dd></div>
        <div><dt>Avaliação</dt><dd>${o.avaliacao ? brl(o.avaliacao) : "não informada"}</dd></div>
      </dl>
      ${tags.length ? `<div class="etiquetas">${tags.map(t => `<span>${esc(t)}</span>`).join("")}</div>` : ""}
      <div class="pe"><a class="botao fino" href="#imovel-${esc(o.id)}">Ver detalhes</a>
        <a class="botao claro fino" href="${esc(o.url)}" target="_blank" rel="noopener">Ir ao leiloeiro ${ICONE.sai}</a>
        <span class="fonte">Fonte: ${esc(o.fonteDom)}</span></div>
    </div></article>`;
}
function ligarCartoes(raiz, aoMudar) {
  raiz.addEventListener("click", e => {
    const b = e.target.closest("button[data-acao]"); if (!b) return;
    const id = b.closest("[data-id]").dataset.id;
    if (b.dataset.acao === "fav") { favs.has(id) ? favs.delete(id) : favs.add(id); gravar("favs", [...favs]); contarFavs(); }
    if (b.dataset.acao === "ocultar") {
      if (ocultos.has(id)) ocultos.delete(id); else { ocultos.add(id); torrada("Imóvel descartado. Ative \"Mostrar descartados\" para vê-lo de novo."); }
      gravar("ocultos", [...ocultos]);
    }
    aoMudar?.();
  });
}
const contarFavs = () => { $("#n-favs").textContent = favs.size; };

// ------------------------------------------------------------------ telas
const app = () => $("#app");
const TELAS = {};

TELAS.inicio = () => {
  const agora0 = new Date(); HV.lotes.forEach(o => derivar(o, agora0));
  const lista = HV.lotes.filter(o => !o.encerrado);
  const st = HV.stats;
  const porCidade = new Map(); lista.forEach(o => { const k = o.cidade + "/" + o.uf; porCidade.set(k, (porCidade.get(k) || 0) + 1); });
  const topo = [...porCidade].sort((a, b) => b[1] - a[1]).slice(0, 5);
  const fontesN = HV.statsFontes;
  app().innerHTML = `
  <section class="envolve heroi">
    <div>
      <p class="rotulo ponto">Leilões de imóveis de todo o Brasil</p>
      <h1>Todos os leilões de imóveis do Brasil, num só lugar.</h1>
      <p class="sub">${nf0.format(lista.length)} imóveis abertos agora, de bancos, governo, tribunais e leiloeiros oficiais. Monitoramos ${nf0.format(fontesN.total)} fontes: a lista oficial de leiloeiros das Juntas Comerciais, Caixa, bancos, PGFN, SPU, Terracap e os tribunais (agenda do TJDFT, Exe-PJe dos 24 TRTs e Justiça Federal).</p>
      <form class="cartao busca-rapida" id="f-rapida">
        <div class="linha"><label for="q-cidade">Cidade</label><input id="q-cidade" list="lista-cidades" placeholder="Ex.: Campinas, SP" autocomplete="off"></div>
        <div class="linha"><label for="q-tipo">Tipo</label><select id="q-tipo"><option value="">Todos</option>${HV.meta.tipos.map(t => `<option>${esc(t)}</option>`).join("")}</select></div>
        <div class="acoes"><button class="botao">Buscar imóveis</button><a class="botao claro" href="#mapa">Mapa</a></div>
      </form>
      <datalist id="lista-cidades">${HV.cidades.map(c => `<option value="${esc(c.cidade)}, ${esc(c.uf)}">`).join("")}</datalist>
      <p class="mini mudo" style="margin-top:10px">Busque sem cadastro · Favoritos e buscas ficam no seu navegador</p>
    </div>
    <aside class="cartao cidades">
      <h2 style="font-size:28px">Onde você quer comprar?</h2>
      <p class="mudo peq" style="margin-top:6px">As cidades com mais imóveis abertos agora.</p>
      <div class="grade">${topo.map(([k, n]) => `<a href="#imoveis" data-cidade="${esc(k)}">${esc(k.split("/")[0])}<small>${n}</small></a>`).join("")}<a href="#imoveis">Buscar em outra cidade</a></div>
      <div class="selecoes">${SELECOES.slice(0, 3).map((s, i) => `<button class="chip" data-sel="${i}">${esc(s[0])}</button>`).join("")}</div>
    </aside>
  </section>
  <section class="numeros"><div class="envolve">
    <div><b>${nf0.format(lista.length)}</b><span>imóveis abertos na busca</span></div>
    <div><b>${nf0.format(new Set(lista.map(o => o.cidade + o.uf)).size)}</b><span>cidades em ${new Set(lista.map(o => o.uf)).size} estados</span></div>
    <div><b>${nf0.format(fontesN.total)}</b><span>fontes monitoradas: leiloeiros, bancos, governo e tribunais</span></div>
    <div><b>${st.desconto_mediano != null ? pct(st.desconto_mediano) : "—"}</b><span>desconto mediano sobre a referência</span></div>
  </div></section>
  <section class="secao"><div class="envolve">
    <header><div><h2>Caixa, bancos e leiloeiros na mesma lista.</h2><p>Atalhos para as buscas mais comuns. Todos os filtros do Leilão Imóvel e do Leilão Aqui estão na busca, juntos.</p></div></header>
    <div class="selecoes">${SELECOES.map((s, i) => `<button class="chip" data-sel="${i}">${esc(s[0])} ↗</button>`).join("")}</div>
  </div></section>
  <section class="secao"><div class="envolve">
    <div class="diferencial">
      <div><p class="rotulo" style="color:inherit;opacity:.8">O diferencial</p>
        <h2>Os leilões que ninguém está mostrando.</h2>
        <p>Juntamos a lista oficial de leiloeiros das Juntas Comerciais com os sites de bancos, PGFN, SPU (imóveis da União), Terracap e as agendas oficiais dos tribunais. Dos ${nf0.format(fontesN.planilha)} sites de leiloeiros da lista oficial, ${nf0.format(fontesN.novas)} não estão entre as fontes de um dos principais agregadores do mercado, que acompanha ${nf0.format(fontesN.concorrente)} sites. O Hasta Vista vai buscar em todos, todos os dias.</p>
        <a class="botao" href="#fontes">Ver as ${nf0.format(fontesN.total)} fontes</a></div>
      <div class="barras">
        ${[["Fontes monitoradas pelo Hasta Vista", fontesN.total], ["Sites acompanhados por um dos principais agregadores", fontesN.concorrente], ["Leiloeiros da lista oficial fora desse agregador", fontesN.novas]].map(([r, v]) => `<div class="b"><span>${esc(r)}: <b>${nf0.format(v)}</b></span><div><i style="width:${Math.round(v / fontesN.total * 100)}%"></i></div></div>`).join("")}
      </div>
    </div>
  </div></section>
  <section class="secao"><div class="envolve">
    <header><div><h2>O lance é só o começo da conta.</h2><p>Antes de dar o lance, veja quanto a compra custa de verdade: comissão do leiloeiro, ITBI, registro e dívidas.</p></div><a class="botao claro" href="#calculadora">Abrir a calculadora</a></header>
    <div class="passos">
      <div class="cartao"><span class="rotulo">Encontre</span><h3>Uma busca, todas as fontes</h3><p class="mudo">Filtre por cidade, bairro, preço, desconto, ocupação, FGTS, financiamento, banco e leiloeiro.</p></div>
      <div class="cartao"><span class="rotulo">Compare</span><h3>Datas e praças claras</h3><p class="mudo">1º e 2º leilão com data, hora e lance mínimo, e o desconto sobre a avaliação ou sobre o 1º leilão.</p></div>
      <div class="cartao"><span class="rotulo">Decida</span><h3>Custo total da compra</h3><p class="mudo">Comissão, ITBI, registro e dívidas somados ao lance, com o preço por m².</p></div>
    </div>
  </div></section>
  <section class="secao"><div class="envolve faq"><h2 style="margin-bottom:14px">Perguntas frequentes</h2>
    ${FAQ.map(([q, r]) => `<details><summary>${esc(q)}</summary><p>${esc(r)}</p></details>`).join("")}
  </div></section>`;
  $("#f-rapida").addEventListener("submit", e => {
    e.preventDefault();
    const v = $("#q-cidade").value.trim(); const tipo = $("#q-tipo").value;
    F = { ...F0, encerrados: false };
    if (v) { const [c, u] = v.split(",").map(s => s.trim()); const achada = HV.cidades.find(x => norm(x.cidade) === norm(c) && (!u || x.uf === u.toUpperCase())); if (achada) F.cidades = [achada.cidade + "/" + achada.uf]; else F.texto = v; }
    if (tipo) F.tipos = [tipo];
    salvarFiltros(); location.hash = "imoveis";
  });
  $$("[data-cidade]").forEach(a => a.addEventListener("click", () => { F = { ...F0, cidades: [a.dataset.cidade] }; salvarFiltros(); }));
  $$("[data-sel]").forEach(b => b.addEventListener("click", () => { F = { ...F0, ...SELECOES[+b.dataset.sel][1] }; salvarFiltros(); location.hash = "imoveis"; }));
};

const SELECOES = [
  ["Imóveis da Caixa", { bancosSo: ["Caixa"] }], ["Aceitam financiamento", { financ: true }], ["Venda direta", { modalidades: ["Venda direta", "Venda direta online"] }],
  ["Judiciais", { modalidades: ["Judicial"] }], ["Extrajudiciais (bancos)", { modalidades: ["Extrajudicial"] }], ["Apartamentos", { tipos: ["Apartamento"] }],
  ["Terrenos", { tipos: ["Terreno"] }], ["Imóveis rurais", { tipos: ["Rural", "Gleba"] }], ["Até R$ 150 mil", { precoMax: 150000 }],
  ["50% ou mais de desconto", { descMin: 50 }], ["Encerram em 7 dias", { data: "7" }], ["Desocupados", { ocupacao: "Desocupado" }],
];
const FAQ = [
  ["O Hasta Vista realiza os leilões?", "Não. Somos um buscador: reunimos os anúncios publicados por leiloeiros oficiais, bancos, órgãos públicos e tribunais. O lance, o cadastro e o pagamento acontecem sempre no site de quem conduz a venda, e o edital de lá é o que vale."],
  ["De onde vêm os imóveis?", "Dos sites de origem: Caixa, bancos (Itaú, Santander, Bradesco, Banco do Brasil, Inter, BRB e outros), PGFN, SPU/VendasGov, Terracap, tribunais (LeiloJus do TJDFT, Exe-PJe dos TRTs, Justiça Federal) e cerca de mil sites de leiloeiros. A lista completa, com a situação de cada fonte, está na página Fontes."],
  ["Com que frequência os dados são atualizados?", "A coleta roda todos os dias. Cada imóvel mostra a fonte e a data em que foi visto. Antes de agir, confira o anúncio e os documentos atuais no site de origem."],
  ["O desconto mostrado é sobre o preço de mercado?", "Não. O desconto é calculado sobre a avaliação informada no anúncio; quando não há avaliação, sobre o valor do 1º leilão. Valor de mercado é outra coisa: compare com vendas na região antes de decidir."],
  ["Quem paga IPTU e condomínio atrasados?", "Depende do edital. Na Caixa, a regra vem no anúncio (às vezes o banco paga acima de 10% da avaliação). Em leilões judiciais, em geral os débitos de IPTU se sub-rogam no preço (art. 130 do CTN), mas condomínio pode ficar com o arrematante. Leia o edital."],
  ["Posso usar FGTS ou financiamento?", "Alguns imóveis aceitam. Use os filtros \"Aceita FGTS\" e \"Aceita financiamento\". As condições finais estão no edital e dependem da aprovação do banco."],
  ["Sou leiloeiro. Como coloco meus lotes aqui?", "Seu site provavelmente já está na nossa lista de fontes. Para entrar mais rápido e com dados completos, publique um arquivo de lotes (feed) no formato da página Para leiloeiros."],
];

TELAS.imoveis = () => {
  const { lista, agora } = resultados();
  const total = lista.length;
  const paginas = Math.max(1, Math.ceil(total / CONFIG.porPagina)); pagina = Math.min(pagina, paginas);
  const fatia = lista.slice((pagina - 1) * CONFIG.porPagina, pagina * CONFIG.porPagina);
  const fUf = facetas("ufs", o => o.uf, agora), fTipo = facetas("tipos", o => o.tipo, agora), fMod = facetas("modalidades", o => o.modalidade || "Não informada", agora);
  const fBanco = facetas("bancos", o => o.banco, agora), fFonte = facetas("fontes", o => o.fonteDom, agora);
  const cidadesEscolhidas = F.cidades;
  const bairros = cidadesEscolhidas.length === 1 ? [...new Set(HV.lotes.filter(o => o.cidade + "/" + o.uf === cidadesEscolhidas[0] && o.bairro).map(o => o.bairro))].sort() : [];
  const titulo = cidadesEscolhidas.length === 1 ? `Imóveis em leilão em ${cidadesEscolhidas[0].replace("/", ", ")}` : F.ufs.length === 1 ? `Imóveis em leilão em ${UF_NOMES[F.ufs[0]]}` : "Imóveis em leilão no Brasil";
  const op = (nome, valor, rotulo, cont, marcado) => `<label class="op"><input type="checkbox" data-lista="${nome}" value="${esc(valor)}" ${marcado ? "checked" : ""}>${esc(rotulo)}<small>${cont ?? ""}</small></label>`;
  const botoes = (nome, opcoes) => `<div class="botoes">${opcoes.map(([v, r]) => `<button type="button" data-botao="${nome}" data-valor="${esc(v)}" aria-pressed="${String(F[nome]) === String(v)}">${esc(r)}</button>`).join("")}</div>`;
  const troca = (nome, rotulo) => `<label class="troca">${esc(rotulo)}<input type="checkbox" data-troca="${nome}" ${F[nome] ? "checked" : ""}></label>`;
  const bancosTodos = [...new Set(HV.lotes.map(o => o.banco).filter(Boolean))].sort();
  app().innerHTML = `<div class="envolve busca">
  <aside class="filtros cartao" id="painel-filtros" aria-label="Filtros">
    <div class="cab"><h2>Filtros</h2><button class="botao claro fino" id="limpar">Limpar</button></div>
    <div class="grupo"><span class="rotulo">Localização</span>
      <div class="lista-busca">${[...new Set([...fUf.keys(), ...F.ufs])].sort().map(u => op("ufs", u, `${u} – ${UF_NOMES[u]}`, fUf.get(u) || 0, F.ufs.includes(u))).join("")}</div>
      <input class="campo" id="busca-cidade" list="lista-cidades2" placeholder="Buscar cidade" style="margin-top:10px">
      <datalist id="lista-cidades2">${HV.cidades.map(c => `<option value="${esc(c.cidade)}/${esc(c.uf)}">`).join("")}</datalist>
      <div class="escolhidos">${F.cidades.map(c => `<button data-tira="cidades" data-valor="${esc(c)}" aria-label="Remover ${esc(c)}">${esc(c)} ×</button>`).join("")}</div>
      ${bairros.length ? `<select class="campo" id="bairro" style="margin-top:8px"><option value="">Todos os bairros</option>${bairros.map(b => `<option ${F.bairros.includes(b) ? "selected" : ""}>${esc(b)}</option>`).join("")}</select>` : `<p class="dica">A cidade vale sozinha. Com uma cidade escolhida, dá para filtrar o bairro.</p>`}
    </div>
    <div class="grupo"><span class="rotulo">Tipo de imóvel</span>${HV.meta.tipos.filter(t => fTipo.has(t) || F.tipos.includes(t)).map(t => op("tipos", t, t, fTipo.get(t) || 0, F.tipos.includes(t))).join("")}</div>
    <div class="grupo"><span class="rotulo">Modalidade de venda</span>${[...HV.meta.modalidades, "Não informada"].filter(m => fMod.has(m) || F.modalidades.includes(m)).map(m => op("modalidades", m, m, fMod.get(m) || 0, F.modalidades.includes(m))).join("")}</div>
    <div class="grupo"><span class="rotulo">Preço (lance mínimo)</span><div class="dupla"><input class="campo" inputmode="numeric" id="precoMin" placeholder="Mínimo" value="${esc(F.precoMin)}"><input class="campo" inputmode="numeric" id="precoMax" placeholder="Máximo" value="${esc(F.precoMax)}"></div></div>
    <div class="grupo"><span class="rotulo">Desconto</span>${botoes("descMin", [[0, "Qualquer"], [20, "20%+"], [40, "40%+"], [50, "50%+"]])}
      <div class="dupla" style="margin-top:8px"><input class="campo" inputmode="numeric" id="descMin" value="${F.descMin}" aria-label="Desconto mínimo em %"><input class="campo" inputmode="numeric" id="descMax" value="${F.descMax}" aria-label="Desconto máximo em %"></div>
      <p class="dica">Sobre a avaliação; sem avaliação, sobre o 1º leilão.</p></div>
    <div class="grupo"><span class="rotulo">Data do leilão</span>${botoes("data", [["qualquer", "Qualquer data"], ["7", "Próximos 7 dias"], ["30", "Próximos 30 dias"]])}
      <label class="mini" for="encerraAte" style="display:block;margin-top:10px">Encerra até</label><input class="campo" type="date" id="encerraAte" value="${esc(F.encerraAte)}"></div>
    <div class="grupo"><span class="rotulo">Data de inclusão</span><label class="mini" for="incluidoDesde">Incluído desde</label><input class="campo" type="date" id="incluidoDesde" value="${esc(F.incluidoDesde)}"></div>
    <div class="grupo"><span class="rotulo">Ocupação</span>${botoes("ocupacao", [["todos", "Todos"], ["Desocupado", "Desocupado"], ["Ocupado", "Ocupado"], ["Não informado", "Não informado"]])}</div>
    <div class="grupo"><span class="rotulo">Quartos</span>${botoes("quartos", [[0, "Qualquer"], [1, "1+"], [2, "2+"], [3, "3+"], [4, "4+"]])}</div>
    <div class="grupo"><span class="rotulo">Vagas</span>${botoes("vagas", [[0, "Qualquer"], [1, "1+"], [2, "2+"], [3, "3+"]])}</div>
    <div class="grupo"><span class="rotulo">Área (m²)</span><div class="dupla"><input class="campo" inputmode="numeric" id="areaMin" placeholder="A partir de" value="${esc(F.areaMin)}"><input class="campo" inputmode="numeric" id="areaMax" placeholder="Até" value="${esc(F.areaMax)}"></div></div>
    <div class="grupo"><span class="rotulo">Pagamento e documentos</span>${troca("financ", "Aceita financiamento")}${troca("parcel", "Aceita parcelamento")}${troca("fgts", "Aceita FGTS")}${troca("matricula", "Com matrícula")}${troca("edital", "Com edital")}</div>
    <div class="grupo"><span class="rotulo">Imóveis da Caixa</span>${troca("caixaDiv10", "Caixa paga dívidas acima de 10%")}${troca("caixaDisputa", "Em disputa (com proposta)")}
      <p class="mini" style="margin:8px 0 4px">Débito de tributos (IPTU)</p>${[["arrematante", "Arrematante paga"], ["caixa", "Caixa paga"], ["caixa_acima_10", "Caixa paga acima de 10% da avaliação"]].map(([v, r]) => op("caixaIptu", v, r, "", F.caixaIptu.includes(v))).join("")}
      <p class="mini" style="margin:8px 0 4px">Débito de condomínio</p>${[["arrematante", "Arrematante paga"], ["arrematante_ate_10", "Arrematante paga até 10% da avaliação"], ["caixa", "Caixa paga"]].map(([v, r]) => op("caixaCond", v, r, "", F.caixaCond.includes(v))).join("")}
      <p class="dica">Só se aplica a imóveis da Caixa (regras do próprio anúncio).</p></div>
    <div class="grupo"><span class="rotulo">Banco / comitente</span><p class="mini">Mostrar só</p>${bancosTodos.map(b => op("bancosSo", b, b, fBanco.get(b) || 0, F.bancosSo.includes(b))).join("") || '<p class="dica">Nenhum banco identificado nestes resultados.</p>'}
      <p class="mini" style="margin-top:8px">Ocultar</p>${bancosTodos.map(b => op("bancosOcultar", b, b, "", F.bancosOcultar.includes(b))).join("")}</div>
    <div class="grupo"><span class="rotulo">Leiloeiro / fonte</span><div class="lista-busca">${[...new Set([...fFonte.keys(), ...F.fontes])].sort((a, b) => (fFonte.get(b) || 0) - (fFonte.get(a) || 0)).map(d => op("fontes", d, HV.nomeFonte(d), fFonte.get(d) || 0, F.fontes.includes(d))).join("")}</div></div>
    <div class="grupo">${troca("encerrados", "Mostrar encerrados")}${troca("descartados", "Mostrar descartados")}</div>
  </aside>
  <section aria-label="Resultados">
    <form class="cartao caixa-texto" id="f-texto" role="search"><input id="texto-livre" placeholder="Descreva o que procura: apartamento 2 quartos em Campinas até 300 mil" value="${esc(F.texto)}" aria-label="Descreva o imóvel que você procura"><button class="botao">Buscar</button></form>
    <div class="resumo-busca"><h1>${esc(titulo)}</h1><p>${plural(total, "imóvel", "imóveis")} ${F.encerrados ? "" : "abertos "}nesta busca${filtrosAtivos().length ? ` · ${plural(filtrosAtivos().length, "filtro")} ativo${filtrosAtivos().length > 1 ? "s" : ""}` : ""}${HV.meta.amostra ? " · dados de amostra" : ""}</p></div>
    <div class="barra-acoes">
      <select id="ordem" aria-label="Ordenar">${Object.entries(ORDENS).map(([k, [r]]) => `<option value="${k}" ${k === ordem ? "selected" : ""}>${esc(r)}</option>`).join("")}</select>
      <button class="botao claro" id="abre-filtros" style="display:none">Filtros</button>
      <button class="botao claro" id="salvar-busca">Salvar busca</button>
      <button class="botao claro" id="compartilhar">Compartilhar</button>
      <button class="botao claro" id="planilha">Planilha</button>
      <a class="botao claro" href="#mapa">Ver no mapa</a>
      <button class="botao claro" id="visao" aria-label="Alternar grade ou lista">${visao === "grade" ? "Lista" : "Grade"}</button>
    </div>
    <div class="rapidos">${RAPIDOS.map(([r, k, v], i) => `<button class="chip" data-rapido="${i}" aria-pressed="${JSON.stringify(F[k]) === JSON.stringify(v)}">${esc(r)}</button>`).join("")}</div>
    <div class="grade-lotes ${visao === "lista" ? "lista" : ""}" id="resultados">${fatia.map(o => cartao(o, agora)).join("") || `<div class="vazio cartao" style="grid-column:1/-1"><h3>Nenhum imóvel com esses filtros.</h3><p class="mudo" style="margin-top:8px">Tire algum filtro ou amplie a região.</p><button class="botao" id="limpar2" style="margin-top:16px">Limpar filtros</button></div>`}</div>
    ${paginas > 1 ? `<nav class="paginas" aria-label="Páginas">${pagina > 1 ? `<button class="botao claro" data-pag="${pagina - 1}">Anterior</button>` : ""}<span class="mudo" style="align-self:center">Página ${pagina} de ${paginas}</span>${pagina < paginas ? `<button class="botao claro" data-pag="${pagina + 1}">Próxima</button>` : ""}</nav>` : ""}
  </section></div>`;

  const refazer = () => { pagina = 1; salvarFiltros(); TELAS.imoveis(); };
  const raiz = app();
  if (matchMedia("(max-width:980px)").matches) { const b = $("#abre-filtros"); b.style.display = ""; b.onclick = () => $("#painel-filtros").classList.toggle("aberto"); }
  $$("input[data-lista]", raiz).forEach(i => i.addEventListener("change", () => { const k = i.dataset.lista; F[k] = i.checked ? [...F[k], i.value] : F[k].filter(x => x !== i.value); refazer(); }));
  $$("button[data-botao]", raiz).forEach(b => b.addEventListener("click", () => { const k = b.dataset.botao; const v = b.dataset.valor; F[k] = typeof F0[k] === "number" ? +v : v; if (k === "descMin") F.descMax = 100; refazer(); }));
  $$("input[data-troca]", raiz).forEach(i => i.addEventListener("change", () => { F[i.dataset.troca] = i.checked; refazer(); }));
  ["precoMin", "precoMax", "areaMin", "areaMax", "descMin", "descMax", "encerraAte", "incluidoDesde"].forEach(id => $("#" + id).addEventListener("change", e => {
    const v = e.target.value.replace(/[^\d-]/g, ""); F[id] = ["descMin", "descMax"].includes(id) ? Math.max(0, Math.min(100, +v || (id === "descMax" ? 100 : 0))) : (e.target.type === "date" ? e.target.value : v); refazer(); }));
  $("#busca-cidade").addEventListener("change", e => { const v = e.target.value.trim(); if (HV.cidades.some(c => c.cidade + "/" + c.uf === v) && !F.cidades.includes(v)) { F.cidades = [...F.cidades, v]; F.bairros = []; refazer(); } });
  $$("[data-tira]", raiz).forEach(b => b.addEventListener("click", () => { F[b.dataset.tira] = F[b.dataset.tira].filter(x => x !== b.dataset.valor); F.bairros = []; refazer(); }));
  $("#bairro")?.addEventListener("change", e => { F.bairros = e.target.value ? [e.target.value] : []; refazer(); });
  const limpar = () => { F = { ...F0 }; refazer(); };
  $("#limpar").onclick = limpar; if ($("#limpar2")) $("#limpar2").onclick = limpar;
  $("#ordem").onchange = e => { ordem = e.target.value; refazer(); };
  $("#visao").onclick = () => { visao = visao === "grade" ? "lista" : "grade"; salvarFiltros(); TELAS.imoveis(); };
  $$("[data-pag]").forEach(b => b.onclick = () => { pagina = +b.dataset.pag; TELAS.imoveis(); scrollTo({ top: 0 }); });
  $$("[data-rapido]").forEach(b => b.onclick = () => { const [, k, v] = RAPIDOS[+b.dataset.rapido]; F[k] = JSON.stringify(F[k]) === JSON.stringify(v) ? F0[k] : v; refazer(); });
  $("#f-texto").addEventListener("submit", e => {
    e.preventDefault(); const txt = $("#texto-livre").value.trim();
    const f = interpretar(txt);
    if (Object.keys(f).length) { F = { ...F0, ...f }; torrada("Entendi: " + resumoFiltros(f)); } else F = { ...F0, texto: txt };
    refazer();
  });
  $("#salvar-busca").onclick = () => {
    const buscas = ler("buscas", []); const nome = titulo + (filtrosAtivos().length ? " · " + resumoFiltros(F) : "");
    buscas.unshift({ nome, filtros: F, ordem, criada: Date.now(), vistos: lista.map(o => o.id) }); gravar("buscas", buscas.slice(0, 30));
    torrada("Busca salva. Ao voltar, mostramos o que entrou de novo.");
  };
  $("#compartilhar").onclick = () => {
    const url = location.href.split(/[?#]/)[0] + "?b=" + encodeURIComponent(btoa(unescape(encodeURIComponent(JSON.stringify(Object.fromEntries(filtrosAtivos().map(k => [k, F[k]]))))))) + "#imoveis";
    dialogo("Compartilhar esta busca", `<p class="peq mudo" style="margin-bottom:10px">Envie o link (WhatsApp, e-mail) ou copie:</p><textarea readonly>${esc(url)}</textarea>
      <p style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap"><a class="botao claro fino" target="_blank" rel="noopener" href="https://wa.me/?text=${encodeURIComponent("Imóveis em leilão: " + url)}">WhatsApp</a><a class="botao claro fino" href="mailto:?subject=${encodeURIComponent("Imóveis em leilão")}&body=${encodeURIComponent(url)}">E-mail</a></p>`);
  };
  $("#planilha").onclick = () => {
    const linhas = [["UF", "Cidade", "Bairro", "Tipo", "Endereço/título", "Área m²", "Quartos", "Lance mínimo", "Avaliação", "Desconto", "Encerra", "Modalidade", "Vendedor", "Fonte", "Link"]]
      .concat(lista.map(o => [o.uf, o.cidade, o.bairro, o.tipo, o.endereco || o.titulo, o.area, o.quartos, o.lance, o.avaliacao, o.desconto != null ? pct(o.desconto) : "", o.prox?.data ? dataBR(o.prox.data) + " " + horaBR(o.prox.data) : "", o.modalidade, o.vendedor, o.fonteDom, o.url]));
    const csv = linhas.map(l => l.map(c => `"${String(c ?? "").replace(/"/g, '""')}"`).join(";")).join("\n");
    try {
      const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(["\ufeff" + csv], { type: "text/csv" })); a.download = "hasta-vista-imoveis.csv"; a.click();
      if (self !== top) setTimeout(() => dialogo("Planilha dos resultados", `<p class="peq mudo" style="margin-bottom:10px">Se o download não começou, copie o conteúdo (separado por ponto e vírgula) e cole no Excel ou no Google Planilhas.</p><textarea readonly>${esc(csv)}</textarea>`), 400);
    } catch { copiar(csv, "Planilha copiada"); }
  };
  ligarCartoes($("#resultados"), () => TELAS.imoveis());
  HV.exportaveis = lista;
};
const RAPIDOS = [["Apartamentos", "tipos", ["Apartamento"]], ["Judicial", "modalidades", ["Judicial"]], ["Extrajudicial", "modalidades", ["Extrajudicial"]],
  ["Venda online", "modalidades", ["Venda online"]], ["Desocupados", "ocupacao", "Desocupado"], ["Aceita financiamento", "financ", true], ["Próximos 7 dias", "data", "7"]];
function resumoFiltros(f) {
  const p = [];
  if (f.tipos?.length) p.push(f.tipos.join(", ")); if (f.quartos) p.push(f.quartos + "+ quartos"); if (f.vagas) p.push(f.vagas + "+ vagas");
  if (f.cidades?.length) p.push(f.cidades.join(", ")); if (f.ufs?.length) p.push(f.ufs.join(", "));
  if (f.precoMax) p.push("até " + brl(+f.precoMax)); if (f.precoMin) p.push("a partir de " + brl(+f.precoMin));
  if (f.descMin) p.push(f.descMin + "%+ de desconto"); if (f.ocupacao && f.ocupacao !== "todos") p.push(f.ocupacao.toLowerCase());
  if (f.modalidades?.length) p.push(f.modalidades.join(", ")); if (f.bancosSo?.length) p.push(f.bancosSo.join(", "));
  if (f.financ) p.push("financiamento"); if (f.fgts) p.push("FGTS"); if (f.parcel) p.push("parcelamento"); if (f.texto) p.push(`"${f.texto}"`);
  return p.join(" · ") || "todos os imóveis";
}

// ------------------------------------------------------------------ página do imóvel
TELAS.imovel = id => {
  const o = HV.porId.get(id);
  if (!o) { app().innerHTML = `<div class="envolve pagina-texto"><h1>Imóvel não encontrado</h1><p>Ele pode ter saído da base ou o link está incompleto.</p><p style="margin-top:16px"><a class="botao" href="#imoveis">Voltar à busca</a></p></div>`; return; }
  const agora = new Date(); derivar(o, agora);
  const fav = favs.has(o.id);
  const titulo = `${o.tipo}${o.quartos ? ` com ${plural(o.quartos, "quarto")}` : ""}${o.bairro ? ` ${preposicao(o.bairro)} ${o.bairro}` : ` em ${o.cidade || ""}`}`;
  const parecidos = HV.lotes.filter(x => x !== o && x.cidade === o.cidade && x.uf === o.uf && (derivar(x, agora), !x.encerrado)).sort((a, b) => (a.tipo === o.tipo ? -1 : 0) - (b.tipo === o.tipo ? -1 : 0) || (b.desconto ?? 0) - (a.desconto ?? 0)).slice(0, 4);
  const resumo = [["Área", area(o.area)], ["Quartos", o.quartos], ["Vagas", o.vagas], ["Tipo", o.tipo], ["Ocupação", o.ocupacao], ["Modalidade", o.modalidade || "Não informada"],
    ["Vendedor / comitente", o.comitente || o.banco], ["Processo", o.processo], ["Matrícula", o.matricula], ["Leiloeiro", o.leiloeiro]].filter(([, v]) => v != null && v !== "");
  const pag = [o.flags & 1 ? "FGTS" : null, o.flags & 2 ? "Financiamento" : null, o.flags & 4 ? "Parcelamento" : null].filter(Boolean);
  const comissaoPadrao = o.comissao ?? ((o.banco === "Caixa" && /Venda|Licita/.test(o.modalidade || "")) ? 0 : 5);
  app().innerHTML = `<div class="envolve">
    <nav class="migalhas" aria-label="Navegação"><a href="#imoveis">Buscar</a>›<a href="#imoveis" data-uf="${esc(o.uf)}">${esc(o.uf)}</a>›<a href="#imoveis" data-cid="${esc(o.cidade + "/" + o.uf)}">${esc(o.cidade)}</a>${o.bairro ? `›<span>${esc(o.bairro)}</span>` : ""}</nav>
    <div class="cab-imovel">
      <div class="selos">${[o.modalidade, o.vendedor, o.encerrado ? "Encerrado" : null].filter(Boolean).map(s => `<span>${esc(s)}</span>`).join("")}</div>
      <h1>${esc(titulo)}</h1>
      <p class="mudo">${esc([o.endereco || o.titulo, o.bairro, o.cidade && o.cidade + "/" + o.uf].filter(Boolean).join(" · "))}</p>
      <div class="acoes"><button class="botao" id="fav-det" aria-pressed="${fav}">${fav ? ICONE.coracaoCheio + " Salvo" : ICONE.coracao + " Salvar"}</button>
        <button class="botao claro" id="comp-det">Compartilhar</button><button class="botao claro" id="ocu-det">${ocultos.has(o.id) ? "Voltar a mostrar" : "Descartar"}</button>
        <button class="botao claro" id="erro-det">Informar erro nos dados</button></div>
    </div>
    <div class="palco">
      <div class="foto">${o.foto ? `<img src="${esc(o.foto)}" alt="Foto do imóvel publicada pela fonte" onerror="this.remove()">` : ""}<div class="sem">${ICONE.casa}<span>Fotos no anúncio de origem</span><a class="botao fino" href="${esc(o.url)}" target="_blank" rel="noopener">Ver anúncio ${ICONE.sai}</a></div></div>
      <div class="mini-mapa" id="mini-mapa" aria-label="Localização aproximada no mapa"></div>
    </div>
    <div class="colunas-imovel">
      <div>
        <section class="bloco"><h2>Resumo</h2><dl class="resumo">${resumo.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl></section>
        <section class="bloco"><h2>Datas e praças</h2>
          <table class="tab stack"><thead><tr><th>Praça</th><th>Encerramento</th><th class="num">Lance mínimo</th><th>Situação</th></tr></thead><tbody>
          ${o.pracas.map(p => `<tr><td>${p.n ? p.n + "º leilão" : "Praça única"}</td><td>${p.data ? dataBR(p.data) + " " + horaBR(p.data) : "—"}</td><td class="num">${brlC(p.valor)}</td><td>${!p.data ? "—" : p.data < agora ? "Encerrada" : p === o.prox ? "<b>Próxima</b>" : "Agendada"}</td></tr>`).join("")}
          </tbody></table>
          <p class="nota">Horários de Brasília. A data e o valor que valem são os do edital no site de origem.</p></section>
        <section class="bloco"><h2>Documentos</h2>
          <p class="mudo">${o.edital || o.matricula_url ? "" : "Edital, matrícula e laudo estão no anúncio de origem."}</p>
          <p style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px">${o.edital ? `<a class="botao claro fino" href="${esc(o.edital)}" target="_blank" rel="noopener">Edital ${ICONE.sai}</a>` : ""}${o.matricula_url ? `<a class="botao claro fino" href="${esc(o.matricula_url)}" target="_blank" rel="noopener">Matrícula ${ICONE.sai}</a>` : ""}<a class="botao claro fino" href="${esc(o.url)}" target="_blank" rel="noopener">Anúncio completo em ${esc(o.fonteDom)} ${ICONE.sai}</a>${(o.tambem_em || []).map(u => `<a class="botao claro fino" href="${esc(u)}" target="_blank" rel="noopener">Também em ${esc(new URL(u).hostname.replace("www.", ""))} ${ICONE.sai}</a>`).join("")}</p></section>
        <section class="bloco"><h2>Dívidas: quem paga</h2>
          ${o.banco === "Caixa" && (o.div_iptu || o.div_cond) ? `<p>IPTU/tributos: <b>${esc(REGRAS[o.div_iptu] || o.div_iptu || "ver anúncio")}</b>. Condomínio: <b>${esc(REGRAS[o.div_cond] || o.div_cond || "ver anúncio")}</b>.</p>`
            : `<p class="mudo">${o.modalidade === "Judicial" ? "Em leilões judiciais, os débitos de IPTU costumam ser pagos com o preço da arrematação (art. 130, parágrafo único, do CTN), salvo regra diferente no edital. Condomínio é dívida do imóvel e pode recair sobre o arrematante se o edital disser. Confira o edital." : o.modalidade === "Extrajudicial" ? "Em leilões de alienação fiduciária (Lei 9.514/97), as regras de IPTU e condomínio vêm no edital; muitas vezes o arrematante assume os débitos. Confira o edital." : "As regras de IPTU e condomínio vêm no edital da venda."}</p>`}</section>
        ${parecidos.length ? `<section class="bloco"><h2>Parecidos em leilão em ${esc(o.cidade)}</h2><div class="parecidos">${parecidos.map(x => `<a href="#imovel-${esc(x.id)}"><span class="mini mudo">${esc(x.tipo)}${x.bairro ? " · " + esc(x.bairro) : ""}</span><b>${brl(x.lance)}</b><span class="mini">${x.desconto != null ? "−" + pct(x.desconto) + " " + esc(x.baseDesc) : ""}</span></a>`).join("")}</div></section>` : ""}
      </div>
      <aside class="lateral">
        <div class="cartao">
          <div class="preco"><div><small>${o.encerrado ? "Último lance mínimo" : "Lance mínimo"}</small><b style="font-size:36px">${brl(o.lance)}</b></div>${o.desconto != null ? `<div class="desc"><strong>−${pct(o.desconto)}</strong><span>${esc(o.baseDesc)}</span></div>` : ""}</div>
          <dl class="resumo" style="grid-template-columns:minmax(0,1fr);margin-top:14px">
            <div><dt>${o.encerrado ? "Encerrou" : "Encerra"}</dt><dd>${o.prox?.data ? dataBR(o.prox.data) + " · " + horaBR(o.prox.data) : o.fim ? dataBR(o.fim) : "ver anúncio"}</dd></div>
            <div><dt>Avaliação</dt><dd>${o.avaliacao ? brlC(o.avaliacao) : "não informada no anúncio"}</dd></div>
            ${pag.length ? `<div><dt>Pagamento</dt><dd>${esc(pag.join(", "))}</dd></div>` : ""}
            <div><dt>Fonte</dt><dd>${esc(o.fonteNome)} <span class="mini mudo">(${esc(o.fonteDom)})</span></dd></div>
          </dl>
          <a class="botao" style="width:100%;margin-top:16px" href="${esc(o.url)}" target="_blank" rel="noopener">Dar lance no site do leiloeiro ${ICONE.sai}</a>
          <p class="nota">O Hasta Vista não recebe lances nem pagamentos. Pague só em contas indicadas no edital oficial.</p>
        </div>
        <div class="cartao custos" id="custos"></div>
      </aside>
    </div></div>`;
  desenharCustos($("#custos"), { lance: o.lance, avaliacao: o.avaliacao, area: o.area, comissao: comissaoPadrao, cidade: o.cidade });
  mapaMini($("#mini-mapa"), o);
  $("#fav-det").onclick = () => { favs.has(o.id) ? favs.delete(o.id) : favs.add(o.id); gravar("favs", [...favs]); contarFavs(); TELAS.imovel(id); };
  $("#ocu-det").onclick = () => { ocultos.has(o.id) ? ocultos.delete(o.id) : ocultos.add(o.id); gravar("ocultos", [...ocultos]); TELAS.imovel(id); };
  $("#comp-det").onclick = () => copiar(location.href.split("#")[0] + "#imovel-" + o.id, "Link do imóvel copiado");
  $("#erro-det").onclick = () => dialogo("Informar erro nos dados", `<p class="peq">Descreva o que está diferente do anúncio de origem. ${CONFIG.contato ? `Envie para <b>${esc(CONFIG.contato)}</b> com o código <b>${esc(o.id)}</b>.` : `Anote o código <b>${esc(o.id)}</b>: o canal de correções entra no ar junto com o site.`}</p>`);
  $$("[data-uf]").forEach(a => a.onclick = () => { F = { ...F0, ufs: [a.dataset.uf] }; salvarFiltros(); });
  $$("[data-cid]").forEach(a => a.onclick = () => { F = { ...F0, cidades: [a.dataset.cid] }; salvarFiltros(); });
};
function preposicao(b) {
  const n = norm(b).split(" ")[0];
  if (/^(vila|chacara|cidade|colonia|fazenda|estancia|quinta|granja|ilha|praia|enseada|lagoa|barra|serra|aldeia|area|zona|quadra|regiao|comunidade|esplanada|alameda|avenida|rua)$/.test(n)) return "na";
  if (/^(jardim|jardins|parque|setor|conjunto|residencial|loteamento|centro|bairro|recreio|alto|morro|condominio|nucleo|distrito|sitio|bosque|portal|campo|bom|novo|pq|jd|res|lot|cj)$/.test(n)) return "no";
  return "em";
}
const REGRAS = { arrematante: "o arrematante paga", caixa: "a Caixa paga", caixa_acima_10: "o arrematante paga até 10% da avaliação; acima disso, a Caixa paga tudo", arrematante_ate_10: "o arrematante paga até 10% da avaliação; a Caixa paga o que exceder" };

// ------------------------------------------------------------------ custos (calculadora)
function custos(e) {
  const lance = +e.lance || 0;
  const comissao = lance * (+e.comissao || 0) / 100;
  const itbi = lance * (+e.itbi || 0) / 100;
  const registro = e.registro !== "" && e.registro != null ? +e.registro : Math.min(15000, Math.max(1500, lance * 0.012));
  const outros = ["iptu", "condominio", "reforma", "desocupacao", "assessoria"].reduce((s, k) => s + (+e[k] || 0), 0);
  return { comissao, itbi, registro, outros, total: lance + comissao + itbi + registro + outros };
}
function desenharCustos(el, base) {
  const st = { lance: base.lance || 0, comissao: base.comissao ?? 5, itbi: 3, registro: "", iptu: 0, condominio: 0, reforma: 0 };
  const draw = () => {
    const c = custos(st);
    el.innerHTML = `<h3>Custo de compra estimado</h3>
      <div class="l"><span>Lance mínimo</span><span>${brl(st.lance)}</span></div>
      <div class="l"><span>Comissão do leiloeiro <input id="c-com" value="${st.comissao}" inputmode="decimal" aria-label="Comissão em %">%</span><span>${brl(c.comissao)}</span></div>
      <div class="l"><span>ITBI${base.cidade ? " " + esc(base.cidade) : ""} <input id="c-itbi" value="${st.itbi}" inputmode="decimal" aria-label="Alíquota de ITBI em %">%</span><span>${brl(c.itbi)}</span></div>
      <div class="l"><span>Registro e carta/escritura (estimativa)</span><span>≈ ${brl(c.registro)}</span></div>
      <div class="l"><span>IPTU e condomínio em aberto <input id="c-div" value="${st.iptu}" inputmode="numeric" aria-label="Dívidas em reais"></span><span>${brl(+st.iptu || 0)}</span></div>
      <div class="l"><span>Reforma / desocupação <input id="c-ref" value="${st.reforma}" inputmode="numeric" aria-label="Reforma em reais"></span><span>${brl(+st.reforma || 0)}</span></div>
      <div class="total"><span>Total para comprar</span><span>${brl(c.total)}</span></div>
      ${base.area ? `<p class="nota">${brl(c.total / base.area)}/m² com os custos.</p>` : ""}
      ${base.avaliacao ? `<p class="nota">Total ${c.total < base.avaliacao ? brl(base.avaliacao - c.total) + " abaixo" : brl(c.total - base.avaliacao) + " acima"} da avaliação (${pct(c.total / base.avaliacao)} do valor).</p>` : ""}
      <p class="nota">ITBI típico de 2% a 3%: confira a alíquota da prefeitura. A comissão costuma ser 5% (Caixa em venda direta/online não cobra). Registro varia pela tabela de cada estado.</p>`;
    const liga = (id, k) => $("#" + id, el).addEventListener("change", ev => { st[k] = ev.target.value.replace(",", ".").replace(/[^\d.]/g, ""); draw(); });
    liga("c-com", "comissao"); liga("c-itbi", "itbi"); liga("c-div", "iptu"); liga("c-ref", "reforma");
  };
  draw();
}
TELAS.calculadora = () => {
  app().innerHTML = `<div class="envolve pagina-texto" style="max-width:1100px"><h1>Calculadora de custo total</h1>
  <p>Some ao lance tudo o que a compra em leilão costuma exigir. Os valores são estimativas para você decidir quanto oferecer; os definitivos vêm do edital, da prefeitura e do cartório.</p>
  <div class="calc"><form id="f-calc">
    <label>Lance que pretende dar (R$)<input id="k-lance" inputmode="numeric" value="200000"></label>
    <label>Avaliação do imóvel (R$) <span>Do edital; serve para comparar</span><input id="k-aval" inputmode="numeric" value="320000"></label>
    <label>Área (m²) <span>Opcional, para o preço por m²</span><input id="k-area" inputmode="numeric" value="70"></label>
    <label>Comissão do leiloeiro (%)<select id="k-com"><option value="5">5% – padrão em leilões judiciais e extrajudiciais</option><option value="0">0% – Caixa em venda direta ou venda online</option><option value="2">2%</option><option value="2.5">2,5%</option><option value="3">3%</option></select></label>
    <label>ITBI (%) <span>Alíquota da prefeitura (2% a 3% na maioria das cidades)</span><input id="k-itbi" inputmode="decimal" value="3"></label>
    <label>Registro e carta/escritura (R$) <span>Deixe em branco para estimar</span><input id="k-reg" inputmode="numeric" value=""></label>
    <label>IPTU atrasado que ficará com você (R$)<input id="k-iptu" inputmode="numeric" value="0"></label>
    <label>Condomínio atrasado que ficará com você (R$)<input id="k-cond" inputmode="numeric" value="0"></label>
    <label>Reforma (R$)<input id="k-ref" inputmode="numeric" value="0"></label>
    <label>Desocupação / advogado (R$)<input id="k-deso" inputmode="numeric" value="0"></label>
  </form><div class="cartao custos" style="padding:24px;align-self:start" id="k-saida"></div></div></div>`;
  const ids = { lance: "k-lance", avaliacao: "k-aval", area: "k-area", comissao: "k-com", itbi: "k-itbi", registro: "k-reg", iptu: "k-iptu", condominio: "k-cond", reforma: "k-ref", desocupacao: "k-deso" };
  const salvo = ler("calc", null); if (salvo) for (const [k, id] of Object.entries(ids)) if (salvo[k] != null) $("#" + id).value = salvo[k];
  const calc = () => {
    const e = {}; for (const [k, id] of Object.entries(ids)) e[k] = $("#" + id).value.replace(/\./g, "").replace(",", ".");
    gravar("calc", Object.fromEntries(Object.entries(ids).map(([k, id]) => [k, $("#" + id).value])));
    const c = custos(e); const aval = +e.avaliacao || 0, ar = +e.area || 0;
    $("#k-saida").innerHTML = `<h3>Resultado</h3>
      <div class="l"><span>Lance</span><span>${brl(+e.lance)}</span></div><div class="l"><span>Comissão</span><span>${brl(c.comissao)}</span></div>
      <div class="l"><span>ITBI</span><span>${brl(c.itbi)}</span></div><div class="l"><span>Registro e carta/escritura</span><span>${e.registro ? "" : "≈ "}${brl(c.registro)}</span></div>
      <div class="l"><span>Dívidas, reforma e desocupação</span><span>${brl(c.outros)}</span></div>
      <div class="total"><span>Total</span><span>${brl(c.total)}</span></div>
      ${ar ? `<p class="nota">${brl(c.total / ar)} por m² com todos os custos.</p>` : ""}
      ${aval ? `<p class="nota">O total equivale a <b>${pct(c.total / aval)}</b> da avaliação: ${c.total < aval ? brl(aval - c.total) + " abaixo" : brl(c.total - aval) + " acima"} dela.</p>` : ""}
      <p class="nota">Lance máximo para gastar até a avaliação: <b>${aval ? brl(Math.max(0, (aval - (c.registro + c.outros)) / (1 + ((+e.comissao || 0) + (+e.itbi || 0)) / 100))) : "—"}</b>.</p>`;
  };
  $("#f-calc").addEventListener("input", calc); calc();
};

// ------------------------------------------------------------------ mapa (canvas próprio; funciona sem internet)
function criarMapa(alvo, pontos, { aoClicar, foco, rotulo } = {}) {
  const M = window.HV_MAPA; const cv = document.createElement("canvas"); alvo.prepend(cv);
  const ctx = cv.getContext("2d"); const caminhos = Object.entries(M.ufs).map(([uf, u]) => [uf, new Path2D(u.d)]);
  const proj = pontos.map(p => ({ p, xy: M.projetar(p.lat, p.lng) }));
  let zm = 1, tx = 0, ty = 0, W = 0, H = 0, sel = null;
  const enquadrar = (x0, y0, x1, y1) => { const s = Math.min(W / (x1 - x0), H / (y1 - y0)) * 0.9; zm = s; tx = W / 2 - s * (x0 + x1) / 2; ty = H / 2 - s * (y0 + y1) / 2; };
  const sonda = document.createElement("i"); sonda.hidden = true; alvo.append(sonda);
  const cor = n => { sonda.style.color = `var(${n})`; return getComputedStyle(sonda).color; };
  function desenhar() {
    const dpr = devicePixelRatio || 1; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    ctx.save(); ctx.translate(tx, ty); ctx.scale(zm, zm);
    ctx.fillStyle = cor("--card"); ctx.strokeStyle = cor("--line"); ctx.lineWidth = 1 / zm;
    for (const [, p] of caminhos) { ctx.fill(p); ctx.stroke(p); }
    ctx.restore();
    const r = Math.max(4.5, Math.min(8, 3 + zm / 2));
    ctx.fillStyle = cor("--verde"); ctx.strokeStyle = cor("--card"); ctx.lineWidth = 1.5;
    for (const q of proj) { const x = q.xy[0] * zm + tx, y = q.xy[1] * zm + ty; if (x < -10 || y < -10 || x > W + 10 || y > H + 10) continue; ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill(); ctx.stroke(); }
    if (sel) { const x = sel.xy[0] * zm + tx, y = sel.xy[1] * zm + ty; ctx.fillStyle = cor("--alerta"); ctx.beginPath(); ctx.arc(x, y, r + 4, 0, 7); ctx.fill(); ctx.stroke();
      if (rotulo) { ctx.font = "600 14px 'DM Sans', sans-serif"; ctx.lineWidth = 4; ctx.strokeStyle = cor("--card"); ctx.strokeText(rotulo, x + r + 10, y + 5); ctx.fillStyle = cor("--ink"); ctx.fillText(rotulo, x + r + 10, y + 5); ctx.lineWidth = 1.5; } }
  }
  function medir() {
    const b = alvo.getBoundingClientRect(); const dpr = devicePixelRatio || 1; const primeira = !W;
    W = b.width; H = Math.max(b.height, 300); cv.width = W * dpr; cv.height = H * dpr;
    if (primeira) { if (foco) { const [x, y] = M.projetar(foco.lat, foco.lng); zm = Math.min(W, H) / 613 * 9; tx = W / 2 - zm * x; ty = H / 2 - zm * y; sel = proj.find(q => q.p === foco) || { xy: [x, y] }; } else enquadrar(0, 0, M.largura, M.altura); }
    desenhar();
  }
  const ro = new ResizeObserver(medir); ro.observe(alvo);
  const zoom = (f, cx = W / 2, cy = H / 2) => { const n = Math.max(0.6, Math.min(400, zm * f)); tx = cx - (cx - tx) * n / zm; ty = cy - (cy - ty) * n / zm; zm = n; desenhar(); };
  cv.addEventListener("wheel", e => { e.preventDefault(); const b = cv.getBoundingClientRect(); zoom(e.deltaY < 0 ? 1.25 : 0.8, e.clientX - b.left, e.clientY - b.top); }, { passive: false });
  let arr = null, moveu = false;
  cv.addEventListener("pointerdown", e => { arr = [e.clientX, e.clientY, tx, ty]; moveu = false; cv.setPointerCapture(e.pointerId); });
  cv.addEventListener("pointermove", e => { if (!arr) return; const dx = e.clientX - arr[0], dy = e.clientY - arr[1]; if (Math.abs(dx) + Math.abs(dy) > 4) moveu = true; tx = arr[2] + dx; ty = arr[3] + dy; desenhar(); });
  cv.addEventListener("pointerup", e => {
    arr = null; if (moveu || !aoClicar) return;
    const b = cv.getBoundingClientRect(); const mx = e.clientX - b.left, my = e.clientY - b.top;
    let melhor = null, d0 = 14 ** 2;
    for (const q of proj) { const d = (q.xy[0] * zm + tx - mx) ** 2 + (q.xy[1] * zm + ty - my) ** 2; if (d < d0) { d0 = d; melhor = q; } }
    if (melhor) { sel = melhor; desenhar(); const perto = proj.filter(q => Math.hypot((q.xy[0] - melhor.xy[0]) * zm, (q.xy[1] - melhor.xy[1]) * zm) < 14).map(q => q.p); aoClicar(perto); }
  });
  return { zoom, enquadrarUF(uf) { const pts = proj.filter(q => q.p.uf === uf); if (!pts.length) return; const xs = pts.map(q => q.xy[0]), ys = pts.map(q => q.xy[1]); enquadrar(Math.min(...xs) - 8, Math.min(...ys) - 8, Math.max(...xs) + 8, Math.max(...ys) + 8); desenhar(); }, todo() { enquadrar(0, 0, M.largura, M.altura); desenhar(); }, parar() { ro.disconnect(); } };
}
function mapaMini(el, o) {
  if (o.lat == null) { el.innerHTML = `<div class="foto" style="height:100%"><div class="sem">Localização não informada</div></div>`; return; }
  criarMapa(el, [o], { foco: o, rotulo: o.cidade });
  el.insertAdjacentHTML("beforeend", `<div class="mapa-info">${o.geo ? "Endereço aproximado" : "Local aproximado: centro de " + esc(o.cidade)}</div>`);
}
TELAS.mapa = () => {
  const { lista, agora } = resultados();
  const comGeo = lista.filter(o => o.lat != null);
  app().innerHTML = `<div class="tela-mapa"><div id="mapa-area"><div class="mapa-ctl"><button id="z-mais" aria-label="Aproximar">+</button><button id="z-menos" aria-label="Afastar">−</button><button id="z-todo" aria-label="Ver o Brasil todo" style="font-size:13px">BR</button></div>
    <div class="mapa-info">${plural(comGeo.length, "imóvel", "imóveis")} no mapa · local aproximado pela cidade · arraste e use a roda do mouse</div></div>
    <aside class="painel-mapa" id="painel-mapa"><p class="rotulo">Mapa</p><h2 style="margin:6px 0 10px">${esc(resumoFiltros(F) === "todos os imóveis" ? "Todos os imóveis abertos" : resumoFiltros(F))}</h2>
    <p class="mudo peq">Toque num ponto para ver os imóveis daquele local. Os filtros da busca valem aqui também.</p><p style="margin-top:14px"><a class="botao claro fino" href="#imoveis">Ajustar filtros</a></p>
    <div style="margin-top:18px" class="selecoes">${[...new Set(comGeo.map(o => o.uf))].sort().map(uf => `<button class="chip" data-ufmapa="${uf}">${uf}</button>`).join("")}</div></aside></div>`;
  const m = criarMapa($("#mapa-area"), comGeo, { aoClicar: function pintar(grupo) {
    $("#painel-mapa").innerHTML = `<p class="rotulo">${plural(grupo.length, "imóvel", "imóveis")} neste ponto</p><div class="grade-lotes lista" style="margin-top:12px;grid-template-columns:minmax(0,1fr)" id="lotes-mapa">${grupo.slice(0, 12).map(o => cartao(o, agora)).join("")}</div>`;
    ligarCartoes($("#lotes-mapa"), () => pintar(grupo));
  } });
  $("#z-mais").onclick = () => m.zoom(1.5); $("#z-menos").onclick = () => m.zoom(1 / 1.5); $("#z-todo").onclick = () => m.todo();
  $$("[data-ufmapa]").forEach(b => b.onclick = () => m.enquadrarUF(b.dataset.ufmapa));
  HV.pararMapa = m.parar;
};

// ------------------------------------------------------------------ favoritos e buscas salvas
TELAS.favoritos = () => {
  const agora = new Date(); HV.lotes.forEach(o => derivar(o, agora));
  const meus = HV.lotes.filter(o => favs.has(o.id));
  const buscas = ler("buscas", []);
  app().innerHTML = `<div class="envolve"><div class="resumo-busca"><h1>Favoritos e buscas salvas</h1><p>Ficam guardados neste navegador. Para receber alertas por e-mail, a versão publicada do Hasta Vista terá conta de usuário.</p></div>
    <h2 style="margin:10px 0 16px">Buscas salvas</h2>
    ${buscas.length ? `<table class="tab stack"><thead><tr><th>Busca</th><th>Salva em</th><th class="num">Novos desde então</th><th></th></tr></thead><tbody>${buscas.map((b, i) => {
      const antes = F; F = { ...F0, ...b.filtros }; const agoraLista = HV.lotes.filter(o => passa(o, agora)); F = antes;
      const vistos = new Set(b.vistos || []); const novos = agoraLista.filter(o => !vistos.has(o.id)).length;
      return `<tr><td>${esc(b.nome)}</td><td>${dataBR(new Date(b.criada))}</td><td class="num">${novos}</td><td><button class="botao fino" data-abre="${i}">Abrir</button> <button class="botao claro fino" data-apaga="${i}">Apagar</button></td></tr>`; }).join("")}</tbody></table>`
      : `<p class="mudo">Nenhuma busca salva. Na busca, use "Salvar busca" e voltaremos a mostrar o que entrou de novo.</p>`}
    <h2 style="margin:36px 0 16px">Imóveis favoritos</h2>
    <div class="grade-lotes" id="grade-favs">${meus.map(o => cartao(o, agora)).join("") || `<p class="mudo">Nenhum favorito ainda. Toque no coração de um imóvel para guardá-lo aqui.</p>`}</div></div>`;
  $$("[data-abre]").forEach(b => b.onclick = () => { const s = buscas[+b.dataset.abre]; F = { ...F0, ...s.filtros }; ordem = s.ordem || ordem; s.vistos = HV.lotes.filter(o => passa(o, agora)).map(o => o.id); gravar("buscas", buscas); salvarFiltros(); location.hash = "imoveis"; });
  $$("[data-apaga]").forEach(b => b.onclick = () => { buscas.splice(+b.dataset.apaga, 1); gravar("buscas", buscas); TELAS.favoritos(); });
  ligarCartoes($("#grade-favs"), () => TELAS.favoritos());
};

// ------------------------------------------------------------------ fontes
TELAS.fontes = async () => {
  if (!HV.fontes) { app().innerHTML = `<div class="carregando">Carregando as fontes…</div>`; HV.fontes = await baixarJSON("data/fontes.json"); }
  const cont = new Map(); HV.lotes.forEach(o => cont.set(o.fonteDom, (cont.get(o.fonteDom) || 0) + 1));
  const fs = HV.fontes; let filtro = { q: "", tipo: "", status: "", uf: "", novo: false }, pg = 1;
  const STATUS = { ativo: "Ativa", sem_lotes_agora: "Sem lotes agora", a_validar: "A validar", a_coletar: "A coletar", descoberta: "Descoberta de leiloeiros", referencia: "Só referência", bloqueada: "Bloqueada", erro: "Com erro", fora_do_ar: "Fora do ar" };
  const TIPO = { leiloeiro: "Leiloeiro", plataforma: "Plataforma", banco: "Banco", governo: "Governo", tribunal: "Tribunal", outro: "Outro", agregador: "Agregador (concorrente)" };
  const desenhar = () => {
    const l = fs.filter(f => (!filtro.q || norm(f.dominio + " " + (f.nome || "") + " " + (f.leiloeiros || "")).includes(norm(filtro.q))) && (!filtro.tipo || f.tipo === filtro.tipo) && (!filtro.status || f.status === filtro.status) && (!filtro.uf || (f.ufs || "").includes(filtro.uf) || f.ufs === "BR") && (!filtro.novo || (/planilha/.test(f.origem || "") && !f.no_leilaoaqui && f.tipo === "leiloeiro")));
    const pags = Math.max(1, Math.ceil(l.length / 50)); pg = Math.min(pg, pags);
    $("#tab-fontes").innerHTML = `<table class="tab stack"><thead><tr><th>Site</th><th>Fonte / leiloeiros</th><th>UFs</th><th>Tipo</th><th>Situação</th><th class="num">Lotes na base</th></tr></thead><tbody>${l.slice((pg - 1) * 50, pg * 50).map(f => `<tr><td><a href="https://${esc(f.dominio)}" target="_blank" rel="noopener">${esc(f.dominio)}</a> ${/planilha/.test(f.origem || "") && !f.no_leilaoaqui && f.tipo === "leiloeiro" ? '<span class="marca-novo" title="Não consta das fontes de um dos principais agregadores">Novo</span>' : ""}</td><td><b>${esc(f.marca || "")}</b>${f.nome && f.nome !== f.marca ? `<br><span class="mini mudo">${esc(f.nome.slice(0, 80))}</span>` : ""}</td><td>${esc(f.ufs === "BR" ? "Brasil" : (f.ufs || "—").replace(/,/g, ", "))}</td><td>${esc(TIPO[f.tipo] || f.tipo)}</td><td>${esc(STATUS[f.status] || f.status)}${f.requer_ip_br ? " · IP do Brasil" : ""}</td><td class="num">${cont.get(f.dominio) || "—"}</td></tr>`).join("")}</tbody></table>
      <nav class="paginas"><span class="mudo">${plural(l.length, "fonte")} · página ${pg} de ${pags}</span>${pg > 1 ? `<button class="botao claro fino" data-pgf="${pg - 1}">Anterior</button>` : ""}${pg < pags ? `<button class="botao claro fino" data-pgf="${pg + 1}">Próxima</button>` : ""}</nav>`;
    $$("[data-pgf]").forEach(b => b.onclick = () => { pg = +b.dataset.pgf; desenhar(); });
  };
  const n = s => fs.filter(s).length;
  app().innerHTML = `<div class="envolve"><div class="resumo-busca"><h1>Fontes monitoradas</h1>
    <p>Cada imóvel vem de um destes sites. A base junta a lista oficial de leiloeiros das Juntas Comerciais (as duas abas da planilha), os sites acompanhados por outros buscadores, e bancos, governo e tribunais. "A validar" são sites que o robô ainda vai visitar para confirmar se estão no ar e se publicam imóveis.</p></div>
    <div class="kpis"><div><b>${nf0.format(fs.length)}</b><span>fontes no total</span></div><div><b>${nf0.format(n(f => f.status === "ativo"))}</b><span>ativas com leilões</span></div>
      <div><b>${nf0.format(n(f => /planilha/.test(f.origem || "") && !f.no_leilaoaqui && f.tipo === "leiloeiro"))}</b><span>leiloeiros da lista oficial fora de um dos principais agregadores</span></div><div><b>${nf0.format(n(f => ["banco", "governo", "tribunal", "plataforma"].includes(f.tipo)))}</b><span>bancos, governo, tribunais e plataformas</span></div>
      <div><b>${nf0.format(n(f => f.status === "a_validar"))}</b><span>a validar pelo robô</span></div></div>
    <div class="filtros-linha"><input id="ff-q" placeholder="Buscar site ou leiloeiro" aria-label="Buscar fonte">
      <select id="ff-tipo" aria-label="Tipo"><option value="">Todos os tipos</option>${Object.entries(TIPO).map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select>
      <select id="ff-status" aria-label="Situação"><option value="">Todas as situações</option>${Object.entries(STATUS).map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select>
      <select id="ff-uf" aria-label="UF"><option value="">Todas as UFs</option>${Object.keys(UF_NOMES).map(u => `<option>${u}</option>`).join("")}</select>
      <label class="troca" style="gap:10px">Só as novas<input type="checkbox" id="ff-novo"></label></div>
    <div id="tab-fontes" class="scroll"></div>
    <section class="tribunais" id="tribunais"><h2>Leilões nos tribunais</h2>
      <p class="mudo">Onde cada tribunal publica os seus leilões e como isso entra no Hasta Vista. A agenda do TJDFT (LeiloJus) e a consulta de leilões do Exe-PJe, usada pelos 24 TRTs, trazem os bens direto do tribunal. Nos demais, a página do tribunal lista os leiloeiros credenciados, e o robô acrescenta os sites deles às fontes.</p>
      <div id="tab-trib" class="scroll"><div class="carregando">Carregando…</div></div></section></div>`;
  baixarJSON("data/tribunais.json").then(ts => {
    const COMO = { leilojus: "Agenda oficial, bem a bem", exe_pje: "Consulta de leilões do Exe-PJe (coletada no Brasil)", descoberta: "Lista de leiloeiros → sites viram fontes", generico: "Portal de leilões do tribunal" };
    const RAMO = { trabalho: "Trabalho", estadual: "Estadual", federal: "Federal" };
    $("#tab-trib").innerHTML = `<table class="tab stack"><thead><tr><th>Tribunal</th><th>Justiça</th><th>UF</th><th>Página de leilões</th><th>Como entra</th><th>Situação</th></tr></thead><tbody>${ts.map(t => `<tr><td><b>${esc(t.sigla)}</b><br><span class="mini mudo">${esc(t.nome)}</span></td><td>${esc(RAMO[t.ramo] || t.ramo)}</td><td>${esc(t.uf.replace(/ /g, ", "))}</td><td>${t.pagina_leiloes ? `<a href="${esc(t.pagina_leiloes)}" target="_blank" rel="noopener">${esc(t.pagina_leiloes.replace(/^https?:\/\//, "").slice(0, 48))}</a>` : `<span class="mudo">a localizar no site ${esc(t.site)}</span>`}${t.notas ? `<br><span class="mini mudo">${esc(t.notas.slice(0, 140))}</span>` : ""}</td><td>${esc(COMO[t.conector] || t.conector)}</td><td>${t.situacao === "verificado" ? "Verificada" : "A verificar"}</td></tr>`).join("")}</tbody></table>`;
  }).catch(() => { $("#tab-trib").innerHTML = `<p class="mudo">Levantamento indisponível.</p>`; });
  $("#ff-q").oninput = e => { filtro.q = e.target.value; pg = 1; desenhar(); };
  for (const k of ["tipo", "status", "uf"]) $("#ff-" + k).onchange = e => { filtro[k] = e.target.value; pg = 1; desenhar(); };
  $("#ff-novo").onchange = e => { filtro.novo = e.target.checked; pg = 1; desenhar(); };
  desenhar();
};

// ------------------------------------------------------------------ páginas de texto
TELAS.leiloeiros = () => {
  app().innerHTML = `<div class="envolve pagina-texto"><h1>Para leiloeiros</h1>
  <p>O Hasta Vista mostra os imóveis do seu site para quem procura em todo o Brasil e manda o interessado direto para a página do lote, onde ele se cadastra e dá o lance. Não cobramos para listar.</p>
  <h2>Seu site provavelmente já está aqui</h2><p>Monitoramos a lista oficial de leiloeiros das Juntas Comerciais. Procure seu domínio na página <a href="#fontes">Fontes</a>. Se estiver como "a validar", o robô ainda vai visitá-lo.</p>
  <h2>Entre mais rápido com um arquivo de lotes (feed)</h2>
  <p>Publique um endereço fixo com seus lotes abertos em JSON (ou CSV com as mesmas colunas). O robô lê esse endereço todos os dias: os dados chegam completos, sem depender da leitura das páginas.</p>
  <pre>{
  "leiloeiro": "Nome do Leiloeiro Oficial",
  "matricula": "JUCESP 000",
  "lotes": [{
    "id": "123-4",
    "url": "https://seusite.com.br/lote/123-4",
    "titulo": "Apartamento 2 quartos – Centro",
    "tipo": "Apartamento",
    "uf": "SP", "cidade": "Campinas", "bairro": "Centro",
    "endereco": "Rua Exemplo, 100, apto 12",
    "area_privativa": 62.5, "quartos": 2, "vagas": 1,
    "modalidade": "Judicial",
    "comitente": "1ª Vara Cível de Campinas", "processo": "0000000-00.0000.8.26.0000",
    "avaliacao": 350000,
    "pracas": [
      {"numero": 1, "data": "2027-02-10T14:00:00-03:00", "valor": 350000},
      {"numero": 2, "data": "2027-02-24T14:00:00-03:00", "valor": 175000}
    ],
    "ocupacao": "Desocupado",
    "aceita_financiamento": false, "aceita_parcelamento": true, "aceita_fgts": false,
    "fotos": ["https://seusite.com.br/fotos/123-4-1.jpg"],
    "edital_url": "https://seusite.com.br/editais/123.pdf",
    "matricula_url": "https://seusite.com.br/matriculas/123-4.pdf"
  }]
}</pre>
  <p>Campos obrigatórios: id, url, tipo, uf, cidade e pelo menos uma praça com data e valor. ${CONFIG.contato ? `Envie o endereço do feed para <b>${esc(CONFIG.contato)}</b>.` : "O canal para cadastrar o endereço do feed entra no ar junto com o site."}</p></div>`;
};
TELAS.sobre = () => {
  const st = HV.stats;
  app().innerHTML = `<div class="envolve pagina-texto"><h1>Como funciona a coleta</h1>
  <p>O Hasta Vista é um serviço de pesquisa. Não conduzimos leilões nem recebemos lances ou pagamentos.</p>
  <h2>De onde vêm os dados</h2><p>Todo dia um robô visita as fontes da página <a href="#fontes">Fontes</a>: as listas oficiais da Caixa por estado, as vitrines dos bancos (Itaú, Santander, Bradesco, Banco do Brasil, Inter, BRB), a PGFN, o VendasGov da SPU, a Terracap, a agenda oficial do TJDFT (LeiloJus), a consulta de leilões do Exe-PJe dos TRTs, os editais da Justiça Federal e os sites de leiloeiros. Para cada site, o robô usa um conector específico quando existe; para a cauda longa de pequenos leiloeiros, um leitor genérico reconhece a página do lote e extrai preço, praças, endereço e documentos.</p>
  <p>Os anúncios, valores e documentos são os publicados na origem. O botão do leiloeiro leva ao anúncio original. Se um mesmo imóvel aparece em duas fontes (por exemplo, na vitrine do banco e no site do leiloeiro), juntamos os dois.</p>
  <h2>Atualização e limites</h2><p>A frequência e a disponibilidade variam por site; uma mudança pode aparecer primeiro na origem. Confira sempre o edital atual antes de agir. Endereços sem número aparecem no mapa pelo centro da cidade.</p>
  ${HV.meta.amostra ? `<h2>Esta versão</h2><p>Esta é uma prévia com uma amostra real de ${nf0.format(st.lotes)} imóveis coletados em ${dataBR(new Date(st.gerado_em))} de ${st.fontes_com_lotes} fontes. Com a coleta diária ligada, a base passa a ter todos os imóveis de todas as fontes.</p>` : ""}</div>`;
};

// ------------------------------------------------------------------ roteador
function rota() {
  HV.pararMapa?.(); HV.pararMapa = null;
  const h = decodeURIComponent(location.hash.slice(1)) || "inicio";
  const tela = h.split("-")[0];
  const id = h.startsWith("imovel-") ? h.slice(7) : null;
  $$(".nav a").forEach(a => a.setAttribute("aria-current", a.getAttribute("href") === "#" + tela ? "page" : "false"));
  $("#nav").classList.remove("aberto");
  if (id) TELAS.imovel(id); else (TELAS[tela] || TELAS.inicio)();
  scrollTo({ top: 0 });
}

async function iniciar() {
  try {
    const d = await baixarJSON("data/lotes.json", n => { $("#prog-txt").textContent = (n / 1048576).toFixed(1) + " MB"; $("#prog").style.width = Math.min(95, n / 300000) + "%"; });
    HV.meta = d; HV.lotes = decodificar(d); HV.lotes.forEach(o => HV.porId.set(o.id, o));
    HV.stats = await baixarJSON("data/stats.json").catch(() => ({}));
    const fontesResumo = await baixarJSON("data/fontes.json").catch(() => []); HV.fontes = fontesResumo;
    const pl = fontesResumo.filter(f => /planilha/.test(f.origem || ""));
    HV.statsFontes = { total: fontesResumo.length, planilha: pl.length, novas: pl.filter(f => !f.no_leilaoaqui && f.tipo === "leiloeiro").length, concorrente: fontesResumo.filter(f => /leilaoaqui/.test(f.origem || "")).length };
    HV.nomeFonte = dom => d.fontes.find(f => f.dominio === dom)?.nome || dom;
    const vistas = new Map(); HV.lotes.forEach(o => { if (o.cidade) vistas.set(o.cidade + "/" + o.uf, { cidade: o.cidade, uf: o.uf, chave: norm(o.cidade) }); });
    HV.cidades = [...vistas.values()].sort((a, b) => a.cidade.localeCompare(b.cidade));
  } catch (e) {
    app().innerHTML = `<div class="envolve pagina-texto"><h1>Não foi possível carregar os dados</h1><p>${esc(e.message)}</p></div>`; return;
  }
  const b = new URLSearchParams(location.search).get("b");
  if (b) { try { F = { ...F0, ...JSON.parse(decodeURIComponent(escape(atob(b)))) }; salvarFiltros(); } catch {} }
  if (HV.meta.amostra) { const a = $("#aviso"); a.hidden = false; a.textContent = `Prévia com amostra real: ${nf0.format(HV.lotes.length)} imóveis de ${HV.meta.fontes.length} fontes, coletados em ${dataBR(new Date(HV.meta.gerado_em))}. Com a coleta diária ligada, entram todas as ${nf0.format(HV.statsFontes.total)} fontes.`; }
  $("#rodape-dados").innerHTML = `<p class="mini">Dados atualizados em ${dataBR(new Date(HV.meta.gerado_em))} · ${plural(HV.lotes.length, "imóvel", "imóveis")} · ${plural(HV.statsFontes.total, "fonte")} monitoradas. Mapa: contornos svg-maps (CC BY 4.0); municípios: IBGE via kelvins/municipios-brasileiros.</p>`;
  contarFavs();
  $("#menu-btn").onclick = () => { const n = $("#nav"); n.classList.toggle("aberto"); $("#menu-btn").setAttribute("aria-expanded", n.classList.contains("aberto")); };
  addEventListener("hashchange", rota);
  addEventListener("claude:export", e => e.detail.setRows("#resultados", (HV.exportaveis || []).map(o => ({ "Cidade": o.cidade + "/" + o.uf, "Tipo": o.tipo, "Endereço": o.endereco || o.titulo, "Lance mínimo": brl(o.lance), "Avaliação": brl(o.avaliacao), "Desconto": o.desconto != null ? pct(o.desconto) : "", "Encerra": o.prox?.data ? dataBR(o.prox.data) : "", "Modalidade": o.modalidade || "", "Fonte": o.fonteDom, "Link": o.url }))));
  const hot = window.claude?.hot;
  const comecar = dados => { if (dados?.F) { F = { ...F0, ...dados.F }; ordem = dados.ordem || ordem; visao = dados.visao || visao; } rota(); };
  hot?.ready ? hot.ready(comecar) : comecar(hot?.data);
}
iniciar();
}
