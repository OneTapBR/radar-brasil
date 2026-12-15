"use strict";
/* Radar Brasil: site estático que lê os JSON de dados/ gerados todo dia pelo robô. */

const $ = (s, el = document) => el.querySelector(s);
const main = $("#conteudo");
const cache = new Map();
const j = (p) => {
  if (!cache.has(p)) cache.set(p, fetch("dados/" + p).then((r) => (r.ok ? r.json() : null)).catch(() => null));
  return cache.get(p);
};

/* ---------- formatação ---------- */
const nf2 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const nf0 = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });
const brl = (v) => (v == null || isNaN(v) ? "—" : "R$ " + nf2.format(v));
const brl0 = (v) => (v == null || isNaN(v) ? "—" : "R$ " + nf0.format(v));
const int = (v) => (v == null || isNaN(v) ? "—" : nf0.format(v));
function brlc(v) {
  if (v == null || isNaN(v)) return "—";
  const a = Math.abs(v);
  if (a >= 1e9) return "R$ " + nf1.format(v / 1e9) + " bi";
  if (a >= 1e6) return "R$ " + nf1.format(v / 1e6) + " mi";
  if (a >= 1e4) return "R$ " + nf1.format(v / 1e3) + " mil";
  return brl0(v);
}
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const data = (s) => (s ? s.slice(0, 10).split("-").reverse().join("/") : "—");
const slug = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const pct = (v) => (v == null ? "—" : nf1.format(v) + "%");
const ICON_PESSOA = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 40 40'%3E%3Crect width='40' height='40' fill='%23DCE1EC'/%3E%3Ccircle cx='20' cy='15' r='7' fill='%238A93A8'/%3E%3Cpath d='M6 38c2-9 8-13 14-13s12 4 14 13' fill='%238A93A8'/%3E%3C/svg%3E";
const foto = (u, alt = "") => `<img src="${esc(u || ICON_PESSOA)}" alt="${esc(alt)}" loading="lazy" onerror="this.src='${ICON_PESSOA}'">`;

/* ---------- componentes ---------- */
function kpis(lista) {
  return `<div class="kpis">${lista.filter(Boolean).map(([v, r, d]) => `<div class="kpi${d ? " destaque" : ""}"><b>${v}</b><span>${r}</span></div>`).join("")}</div>`;
}

function barras(itens, { fmt = brlc, max, duplo = false } = {}) {
  if (!itens.length) return `<p class="vazio">Sem dados.</p>`;
  const m = max || Math.max(...itens.map((i) => Math.max(i[1] || 0, i[2] || 0)), 1);
  return `<div class="barras">${itens.map(([n, v, v2, link]) => `
    <div class="barra-l"><span class="nome" title="${esc(n)}">${link ? `<a href="${link}">${esc(n)}</a>` : esc(n)}</span>
      <span class="trilho"><span class="ench" style="width:${(100 * (v || 0)) / m}%"></span>${duplo ? `<span class="ench b" style="width:${(100 * (v2 || 0)) / m}%;opacity:.85"></span>` : ""}</span>
      <span class="v">${fmt(v)}${duplo ? " · " + fmt(v2) : ""}</span></div>`).join("")}</div>`;
}

function colunas(itens, cores) {
  const m = Math.max(...itens.map((i) => i.partes.reduce((a, b) => a + b, 0)), 1);
  return `<div class="colunas" role="img">${itens.map((i) => `
    <div class="col" title="${esc(i.titulo)}"><div class="pilha" style="height:${(100 * i.partes.reduce((a, b) => a + b, 0)) / m}%">
      ${i.partes.map((p, k) => `<i style="flex:${p} 0 0;background:${cores[k]}"></i>`).join("")}</div><span class="ano">${esc(i.rotulo)}</span></div>`).join("")}</div>`;
}

/* Tabela com busca, filtros, ordenação e páginas. Colunas: {t, k(valor), f(html), n(numérica), w}. */
function tabela(el, { colunas: cols, linhas, busca, filtros = [], porPagina = 50, ordem, vazio = "Nada encontrado." }) {
  let q = "", pag = 0, ord = ordem ? { ...ordem } : null;
  const valsFiltro = filtros.map(() => "");
  const idBase = "t" + Math.random().toString(36).slice(2, 7);
  el.innerHTML = `<div class="ferramentas">
      ${busca ? `<input type="search" placeholder="Buscar…" aria-label="Buscar na tabela" id="${idBase}q">` : ""}
      ${filtros.map((f, i) => `<select aria-label="${esc(f.t)}" data-i="${i}"><option value="">${esc(f.t)}: todos</option>${f.opcoes.map((o) => `<option>${esc(o)}</option>`).join("")}</select>`).join("")}
      <span class="cont"></span></div>
    <div class="rolagem"><table><thead><tr>${cols.map((c, i) => `<th class="${c.n ? "n " : ""}${c.k ? "ord" : ""}" data-i="${i}" scope="col">${esc(c.t)}</th>`).join("")}</tr></thead><tbody></tbody></table></div>
    <div class="paginas"></div>`;
  const tb = $("tbody", el), cont = $(".cont", el), pags = $(".paginas", el);
  const desenhar = () => {
    let ls = linhas;
    if (q) { const qq = slug(q).replace(/-/g, " "); ls = ls.filter((l) => slug(busca(l)).replace(/-/g, " ").includes(qq)); }
    filtros.forEach((f, i) => { if (valsFiltro[i]) ls = ls.filter((l) => f.v(l) === valsFiltro[i]); });
    if (ord) {
      const c = cols[ord.i], s = ord.d === "desc" ? -1 : 1;
      ls = [...ls].sort((a, b) => { const x = c.k(a), y = c.k(b); return (x == null) - (y == null) || (x < y ? -s : x > y ? s : 0); });
    }
    const tot = Math.max(1, Math.ceil(ls.length / porPagina));
    pag = Math.min(pag, tot - 1);
    const fatia = ls.slice(pag * porPagina, (pag + 1) * porPagina);
    tb.innerHTML = fatia.length ? fatia.map((l) => `<tr>${cols.map((c) => `<td class="${c.n ? "n" : ""}">${c.f ? c.f(l) : esc(c.k(l))}</td>`).join("")}</tr>`).join("")
      : `<tr><td colspan="${cols.length}" class="vazio">${esc(vazio)}</td></tr>`;
    cont.textContent = `${int(ls.length)} ${ls.length === 1 ? "linha" : "linhas"}`;
    $$("th", el).forEach((th) => th.removeAttribute("aria-sort"));
    if (ord) $(`th[data-i="${ord.i}"]`, el).setAttribute("aria-sort", ord.d === "desc" ? "descending" : "ascending");
    pags.innerHTML = tot > 1 ? `<button data-p="-1" ${pag ? "" : "disabled"}>← Anterior</button><span>Página ${pag + 1} de ${tot}</span><button data-p="1" ${pag < tot - 1 ? "" : "disabled"}>Próxima →</button>` : "";
  };
  if (busca) $("input", el).addEventListener("input", (e) => { q = e.target.value; pag = 0; desenhar(); });
  $$("select", el).forEach((s) => s.addEventListener("change", (e) => { valsFiltro[+s.dataset.i] = e.target.value; pag = 0; desenhar(); }));
  $$("th.ord", el).forEach((th) => th.addEventListener("click", () => {
    const i = +th.dataset.i;
    ord = ord && ord.i === i ? { i, d: ord.d === "desc" ? "asc" : "desc" } : { i, d: cols[i].n ? "desc" : "asc" };
    desenhar();
  }));
  pags.addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; pag += +b.dataset.p; desenhar(); el.scrollIntoView({ block: "start" }); });
  desenhar();
}
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

function abas(el, defs) {
  el.innerHTML = `<div class="abas" role="tablist">${defs.map((d, i) => `<button role="tab" aria-selected="${i === 0}" data-i="${i}">${esc(d.t)}${d.c != null ? `<span class="c">${esc(d.c)}</span>` : ""}</button>`).join("")}</div><div class="aba-corpo"></div>`;
  const corpo = $(".aba-corpo", el);
  const abrir = (i) => {
    $$(".abas button", el).forEach((b) => b.setAttribute("aria-selected", String(+b.dataset.i === i)));
    corpo.innerHTML = `<p class="carregando">Carregando…</p>`;
    Promise.resolve(defs[i].r(corpo)).catch((e) => { corpo.innerHTML = `<p class="vazio">Não foi possível carregar (${esc(e.message)}).</p>`; });
  };
  $(".abas", el).addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) abrir(+b.dataset.i); });
  abrir(0);
}

const cab = (titulo, texto, migalha) => `${migalha ? `<p class="migalha">${migalha}</p>` : ""}<header class="pag-cab"><h1>${titulo}</h1>${texto ? `<p>${texto}</p>` : ""}</header>`;
const bloco = (titulo, texto, corpo, id) => `<section class="bloco"${id ? ` id="${id}"` : ""}><div class="bloco-cab"><div><h2>${titulo}</h2>${texto ? `<p>${texto}</p>` : ""}</div></div>${corpo}</section>`;
const fonte = (url, rot = "Fonte oficial") => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(rot)} ↗</a>`;

/* ---------- páginas ---------- */
const rotas = [];
const rota = (re, fn) => rotas.push([re, fn]);

let contadorTimer = null;
rota(/^\/?$/, async () => {
  const [r, deps, sens] = await Promise.all([j("resumo.json"), j("camara/deputados.json"), j("senado/senadores.json")]);
  if (!r) return `<p class="vazio">Os dados ainda não foram gerados. Rode o robô (veja o README).</p>`;
  const folhaMes = (r.camara.folhaMes || 0) + (r.senado.folhaMes || 0) + (r.executivo.folha || 0);
  const em = r.emendas || {};
  const anos = Object.entries(em.porAno || {}).filter(([a]) => +a >= 2016);
  const exDeps = (deps || []).filter((d) => d.ex);
  const topCota = [...exDeps.map((d) => ({ ...d, c: "d" })), ...(sens || []).map((s) => ({ ...s, c: "s" }))].sort((a, b) => b.cotaAno - a.cotaAno).slice(0, 10);
  const ano = (r.atualizado || "").slice(0, 4);
  const html = `
  <section class="hero">
    <div>
      <h1>Quanto ganha e o que faz cada um no poder federal.</h1>
      <p class="lead">Do presidente ao secretário de gabinete: salários, equipe, cota parlamentar, votos, projetos e emendas. Tudo tirado dos dados oficiais e conferido todo dia.</p>
      <p class="nota">Atualizado em ${data(r.atualizado)} às ${(r.atualizado || "").slice(11, 16)}.</p>
    </div>
    <figure class="radar" aria-hidden="true">
      <svg viewBox="-120 -120 240 240">
        <defs><radialGradient id="g-f"><stop offset="0" stop-color="var(--radar-1)"/><stop offset="1" stop-color="var(--radar-2)"/></radialGradient>
        <linearGradient id="g-v" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="var(--ambar)" stop-opacity="0"/><stop offset="1" stop-color="var(--ambar)" stop-opacity=".55"/></linearGradient></defs>
        <circle r="110" fill="url(#g-f)"/><g class="aneis"><circle r="28"/><circle r="55"/><circle r="82"/><circle r="110"/><path d="M-110 0H110M0-110V110"/></g>
        <g class="varredura"><path d="M0 0 L110 0 A110 110 0 0 0 77.8 -77.8 Z" fill="url(#g-v)"/><path d="M0 0 L110 0" class="linha"/></g>
        <g><circle class="blip" cx="-52" cy="-40" r="4"/><text class="blip-rot" x="-46" y="-37">Câmara 513</text>
        <circle class="blip" cx="40" cy="-62" r="4"/><text class="blip-rot" x="46" y="-59">Senado 81</text>
        <circle class="blip" cx="58" cy="34" r="4"/><text class="blip-rot" x="20" y="48">STF 11</text>
        <circle class="blip" cx="-38" cy="58" r="4"/><text class="blip-rot" x="-32" y="61">Executivo</text>
        <circle class="blip" cx="-80" cy="12" r="3"/><text class="blip-rot" x="-100" y="26">27 estados</text></g>
      </svg>
    </figure>
  </section>
  <a class="contador" href="#/salarios">
    <span class="rot">Salários pagos neste mês pela Câmara, pelo Senado e pelo Executivo federal, até agora</span>
    <span class="n" id="cont-n">R$ 0</span>
    <span class="det">Estimativa proporcional ao dia, a partir das últimas folhas publicadas: Câmara ${brlc(r.camara.folhaMes)} (${esc(r.camara.mesFolha || "")}), Senado ${brlc(r.senado.folhaMes)} (${esc(r.senado.mesFolha || "")}), Executivo civil e militar ${brlc(r.executivo.folha)}. Não inclui Judiciário, estatais nem benefícios previdenciários do INSS.</span>
  </a>
  <div class="grade">
    <a class="cartao" href="#/camara"><span class="t">Câmara dos Deputados</span><span class="k">${int(r.camara.deputados)} deputados</span><span class="r">${int(r.camara.secretarios)} secretários de gabinete · cota de ${brlc(r.camara.cotaAno)} em ${ano}</span></a>
    <a class="cartao" href="#/senado"><span class="t">Senado Federal</span><span class="k">${int(r.senado.senadores)} senadores</span><span class="r">${int(r.senado.pessoas)} pessoas na folha nominal · ${int(r.senado.terceirizados)} terceirizados</span></a>
    <a class="cartao" href="#/executivo"><span class="t">Executivo federal</span><span class="k">${int(r.executivo.pessoas)} pessoas</span><span class="r">folha bruta de ${brlc(r.executivo.folha)} por mês · ${int(r.executivo.acimaTeto)} acima do teto</span></a>
    <a class="cartao" href="#/judiciario"><span class="t">Judiciário</span><span class="k">${r.judiciario.stf.length} de 11 no STF</span><span class="r">Subsídio de ${brl(r.judiciario.subsidio)}, o teto de todo o serviço público</span></a>
    <a class="cartao" href="#/emendas"><span class="t">Emendas parlamentares</span><span class="k">${brlc(em.saldoTotal)}</span><span class="r">empenhados e ainda não pagos, em ${int(em.total)} emendas desde 2014</span></a>
    <a class="cartao" href="#/estados"><span class="t">Por estado</span><span class="k">27 unidades</span><span class="r">governador, senadores, bancada federal, assembleia e emendas recebidas</span></a>
  </div>
  ${bloco("Quanto ganha cada cargo", "Subsídio bruto mensal fixado em lei. Auxílios, cota e verbas indenizatórias vêm por fora e aparecem na página de cada um.",
    `<div class="rolagem"><table><thead><tr><th>Poder</th><th>Cargo</th><th class="n">Por mês</th><th class="n">Pessoas</th><th>Base legal</th></tr></thead><tbody>
    ${r.subsidios.map((c) => `<tr><td>${esc(c.poder)}</td><td>${esc(c.cargo)}</td><td class="n">${c.valor ? brl(c.valor) : `<a href="#/estados">varia</a>`}</td><td class="n">${int(c.qtd)}</td><td><small>${esc(c.base)}</small></td></tr>`).join("")}
    </tbody></table></div><p class="nota">${esc(r.governadores?.nota || "")}</p>`)}
  <div class="grade-2">
    ${bloco("Emendas: indicado × pago", "Valor empenhado (reservado) e pago, ano a ano, somando restos a pagar.",
      colunas(anos.map(([a, v]) => ({ rotulo: a, titulo: `${a}: empenhado ${brlc(v.emp)}, pago ${brlc((v.pago || 0) + (v.rpPago || 0))}`, partes: [(v.pago || 0) + (v.rpPago || 0), Math.max(0, (v.emp || 0) - (v.pago || 0) - (v.rpPago || 0))] })), ["var(--verde)", "var(--ambar)"]) +
      `<div class="legenda"><span><i style="background:var(--verde)"></i>Pago</span><span><i style="background:var(--ambar)"></i>Empenhado e ainda não pago</span></div>`)}
    ${bloco(`Quem mais usou a cota em ${ano}`, "Reembolsos de despesas do mandato: passagem, aluguel de carro, escritório, divulgação.",
      barras(topCota.map((p) => [`${p.nome} (${p.partido}-${p.uf})`, p.cotaAno, null, p.c === "d" ? `#/deputado/${p.id}` : `#/senador/${p.id}`])))}
  </div>`;
  setTimeout(() => {
    clearInterval(contadorTimer);
    const el = $("#cont-n");
    if (!el) return;
    const tick = () => {
      const d = new Date(), ini = new Date(d.getFullYear(), d.getMonth(), 1), fim = new Date(d.getFullYear(), d.getMonth() + 1, 1);
      el.textContent = brl0((folhaMes * (d - ini)) / (fim - ini));
    };
    tick();
    contadorTimer = setInterval(() => (document.body.contains(el) ? tick() : clearInterval(contadorTimer)), 1000);
  });
  return html;
});

function tabelaParlamentares(el, lista, tipo) {
  const ufs = [...new Set(lista.map((p) => p.uf))].sort(), partidos = [...new Set(lista.map((p) => p.partido))].sort();
  const link = (p) => (tipo === "d" ? `#/deputado/${p.id}` : `#/senador/${p.id}`);
  tabela(el, {
    linhas: lista, busca: (p) => `${p.nome} ${p.partido} ${p.uf}`, porPagina: 60, ordem: { i: 0, d: "asc" },
    filtros: [{ t: "Estado", opcoes: ufs, v: (p) => p.uf }, { t: "Partido", opcoes: partidos, v: (p) => p.partido }],
    colunas: [
      { t: "Nome", k: (p) => slug(p.nome), f: (p) => `<span class="pessoa">${foto(p.foto)}<a href="${link(p)}">${esc(p.nome)}</a></span>` },
      { t: "Partido-UF", k: (p) => p.partido + p.uf, f: (p) => `${esc(p.partido)}-${esc(p.uf)}` },
      { t: "Proposições", n: 1, k: (p) => p.props, f: (p) => int(p.props) },
      { t: "Projetos (1º autor)", n: 1, k: (p) => p.pl, f: (p) => int(p.pl) },
      { t: "Presença", n: 1, k: (p) => p.pres, f: (p) => pct(p.pres) },
      { t: "Cota no ano", n: 1, k: (p) => p.cotaAno, f: (p) => brl0(p.cotaAno) },
      { t: "Equipe", n: 1, k: (p) => p.equipe, f: (p) => int(p.equipe) },
      { t: "Folha do gabinete/mês", n: 1, k: (p) => p.folhaGab, f: (p) => brl0(p.folhaGab) },
      { t: "Emendas empenhadas", n: 1, k: (p) => p.emp ?? null, f: (p) => (p.em ? `<a href="#/emendas/${p.em}">${brlc(p.emp)}</a>` : "—") },
      { t: "Emendas pagas", n: 1, k: (p) => p.pago ?? null, f: (p) => brlc(p.pago) },
    ],
  });
}

rota(/^\/camara$/, async () => {
  const [deps, info, r] = await Promise.all([j("camara/deputados.json"), j("camara/info.json"), j("resumo.json")]);
  const ex = deps.filter((d) => d.ex);
  const g = info?.folha?.grupos || {};
  setTimeout(() => tabelaParlamentares($("#tab-dep"), ex, "d"));
  return cab("Câmara dos Deputados", `Os ${ex.length} deputados em exercício na ${info?.legislatura}ª legislatura (2023–2027). Clique num nome para ver gabinete, gastos, votos, projetos e emendas.`) +
    kpis([[brl(info?.salarioDeputado), "salário bruto de cada deputado", 1], [int(info?.secretariosTotal), "secretários parlamentares nos gabinetes"],
      [brlc(r?.camara?.cotaAno), "cota parlamentar reembolsada no ano"], [int(info?.votacoesPlenario), "votações nominais no plenário"],
      [brlc(r?.camara?.folhaMes), `folha total da Câmara (${esc(info?.folha?.mes || "")})`]]) +
    `<section class="bloco"><div id="tab-dep"></div></section>` +
    bloco("Folha da Câmara por grupo", `Mês ${esc(info?.folha?.mes || "")}. A Câmara publica a folha por cargo, sem nome; o salário de cada secretário de gabinete vem da tabela oficial do nível do cargo (SP-01 a SP-25). ${info?.folha ? fonte(info.folha.fonte) : ""}`,
      barras(Object.entries(g).sort((a, b) => b[1].bruto - a[1].bruto).map(([k, v]) => [`${k} (${int(v.n)})`, v.bruto]))) +
    bloco("Tabela do secretariado parlamentar", "Salário bruto mensal por nível (vencimento + gratificação de representação de gabinete de 100%).",
      `<div class="rolagem"><table><thead><tr><th>Nível</th><th class="n">Vencimento</th><th class="n">Bruto</th></tr></thead><tbody>${Object.entries(info?.tabelaSP || {}).map(([n, v]) => `<tr><td>SP-${String(n).padStart(2, "0")}</td><td class="n">${brl(v)}</td><td class="n">${brl(2 * v)}</td></tr>`).join("")}</tbody></table></div>`);
});

rota(/^\/senado$/, async () => {
  const [sens, r, info] = await Promise.all([j("senado/senadores.json"), j("resumo.json"), j("senado/info.json")]);
  setTimeout(() => tabelaParlamentares($("#tab-sen"), sens, "s"));
  return cab("Senado Federal", "Os 81 senadores em exercício. O Senado publica a folha com nome: cada gabinete mostra quem trabalha lá e quanto recebeu.") +
    kpis([[brl(46366.19), "salário bruto de cada senador", 1], [int(info?.pessoasNaFolha), `pessoas na folha (${esc(info?.mesFolha || "")})`],
      [brlc(info?.folhaTotal), "folha bruta do mês"], [int(info?.terceirizados), "terceirizados ativos"], [brlc(r?.senado?.cotaAno), "CEAPS reembolsada no ano"]]) +
    `<section class="bloco"><div id="tab-sen"></div></section>
     <p class="nota">Toda a folha nominal do Senado, com busca por nome, está em <a href="#/salarios">Salários</a>. Os terceirizados (limpeza, copa, segurança…) estão em <a href="#/terceirizados">Terceirizados</a>.</p>`;
});

async function paginaParlamentar(tipo, id) {
  const ehDep = tipo === "d";
  const [d, lista] = await Promise.all([j(ehDep ? `camara/dep/${id}.json` : `senado/sen/${id}.json`), j(ehDep ? "camara/deputados.json" : "senado/senadores.json")]);
  if (!d) return `<p class="vazio">Parlamentar não encontrado.</p>`;
  const s = (lista || []).find((x) => String(x.id) === String(id)) || {};
  const casa = ehDep ? "Câmara" : "Senado";
  const eq = d.gabineteEquipe || [];
  const props = d.proposicoes || {};
  const vc = d.votos?.contagem || {};
  const ano = new Date().getFullYear();
  const html = `<p class="migalha"><a href="${ehDep ? "#/camara" : "#/senado"}">${casa}</a> › ${esc(d.nome)}</p>
  <section class="perfil">${foto(d.foto, d.nome)}<div>
    <h1>${esc(d.nome)}</h1>
    <p class="sub">${ehDep ? "Deputado(a) federal" : "Senador(a)"} · ${esc(d.partido)}-${esc(d.uf)}${d.nomeCivil ? ` · ${esc(d.nomeCivil)}` : ""}</p>
    <div class="etiquetas">${ehDep ? `<span class="etq ${d.emExercicio ? "ok" : ""}">${d.emExercicio ? "Em exercício" : esc(d.situacao || "Fora do exercício")}</span>` : `<span class="etq ok">Mandato até ${data(d.fimMandato)}</span>`}
      ${d.escolaridade ? `<span class="etq">${esc(d.escolaridade)}</span>` : ""}${d.email ? `<a class="etq" href="mailto:${esc(d.email)}">${esc(d.email)}</a>` : ""}
      ${s.votos22 ? `<span class="etq">${int(s.votos22)} votos em 2022</span>` : ""}
      <a class="etq" href="${ehDep ? `https://www.camara.leg.br/deputados/${id}` : esc(d.pagina)}" target="_blank" rel="noopener">Página oficial ↗</a></div>
  </div></section>
  ${kpis([[brl(d.salario), "salário bruto (subsídio)", 1],
    d.salarioPago ? [brl(d.salarioPago.liquido), `líquido recebido em ${esc(d.salarioPago.mes)}`] : null,
    [`${int(eq.length)}`, "pessoas no gabinete"], [brl0(eq.reduce((a, p) => a + (p.bruto || 0), 0)), "folha do gabinete por mês"],
    [brl0(d.cota?.porAno?.[ano] || 0), `cota reembolsada em ${ano}`], [int(Object.values(props.porTipo || {}).reduce((a, b) => a + b, 0)), "proposições apresentadas"],
    [s.pres != null ? pct(s.pres) : "—", ehDep ? "presença no plenário" : "presença nas votações"],
    s.em ? [brlc(s.emp), `emendas empenhadas · ${brlc(s.pago)} pagas`] : null])}
  <div id="abas"></div>`;
  setTimeout(() => abas($("#abas"), [
    { t: "Gabinete", c: eq.length, r: (el) => {
      el.innerHTML = `<p class="nota">${ehDep ? "Secretários parlamentares lotados no gabinete. Salário bruto pelo nível do cargo na tabela oficial (vencimento + 100% de gratificação de gabinete); não inclui auxílios." : "Servidores lotados no gabinete e nos escritórios de apoio do senador, com o valor efetivamente pago no mês (folha nominal do Senado)."}</p><div id="t"></div>`;
      tabela($("#t", el), { linhas: eq, busca: (p) => p.nome + " " + (p.cargo || ""), ordem: { i: 2, d: "desc" },
        colunas: ehDep ? [{ t: "Nome", k: (p) => p.nome }, { t: "Nível", k: (p) => p.cargo }, { t: "Bruto/mês", n: 1, k: (p) => p.bruto, f: (p) => brl(p.bruto) }, { t: "Desde", k: (p) => p.desde, f: (p) => data(p.desde) }]
          : [{ t: "Nome", k: (p) => p.nome }, { t: "Cargo", k: (p) => p.cargo || "" }, { t: "Bruto", n: 1, k: (p) => p.bruto, f: (p) => brl(p.bruto) }, { t: "Líquido", n: 1, k: (p) => p.liquido, f: (p) => brl(p.liquido) }, { t: "Auxílios e indenizações", n: 1, k: (p) => p.indeniz, f: (p) => brl(p.indeniz) }, { t: "Lotação", k: (p) => p.lotacao || "" }] });
    } },
    { t: "Cota parlamentar", c: d.cota ? brlc(Object.values(d.cota.porAno).reduce((a, b) => a + b, 0)) : 0, r: (el) => {
      const c = d.cota;
      if (!c) { el.innerHTML = `<p class="vazio">Sem reembolsos registrados.</p>`; return; }
      el.innerHTML = `<div class="grade-2"><div><h3>Por ano</h3>${barras(Object.entries(c.porAno).map(([a, v]) => [a, v]))}</div><div><h3>Por tipo de despesa</h3>${barras(Object.entries(c.porCategoria).slice(0, 12))}</div></div>
        <h3 style="margin-top:1.5rem">Maiores fornecedores</h3>${barras(c.fornecedores.slice(0, 15).map(([f, v]) => [f.replace(" | ", " · CNPJ/CPF "), v]))}
        <h3 style="margin-top:1.5rem">Últimos documentos</h3><div id="t"></div>`;
      tabela($("#t", el), { linhas: c.documentos, busca: (x) => x.join(" "), porPagina: 30,
        colunas: [{ t: "Data", k: (x) => x[0], f: (x) => data(x[0]) }, { t: "Despesa", k: (x) => x[1] }, { t: "Fornecedor", k: (x) => x[2] }, { t: "Valor", n: 1, k: (x) => x[3], f: (x) => brl(x[3]) },
          { t: ehDep ? "Nota" : "Detalhe", k: (x) => x[4], f: (x) => (ehDep ? (x[4] ? `<a href="${esc(x[4])}" target="_blank" rel="noopener">ver ↗</a>` : "—") : esc(x[4] || "")) }] });
    } },
    { t: "Proposições", c: (props.lista || []).length, r: (el) => {
      const tipos = Object.entries(props.porTipo || {}).sort((a, b) => b[1] - a[1]);
      el.innerHTML = `<p class="nota">Tudo o que assinou na legislatura, por tipo: ${tipos.map(([t, n]) => `<b>${esc(t)}</b> ${int(n)}`).join(" · ") || "nada"}. Abaixo, os projetos que podem virar lei ou mudar a Constituição (PL, PLP, PEC, PDL…). ${int(props.viraramLei)} viraram norma com ele(a) como primeiro autor.</p><div id="t"></div>`;
      tabela($("#t", el), { linhas: props.lista || [], busca: (p) => `${p.t} ${p.n || ""} ${p.ident || ""} ${p.e} ${p.s}`, porPagina: 25, ordem: { i: 1, d: "desc" },
        filtros: [{ t: "Tipo", opcoes: [...new Set((props.lista || []).map((p) => p.t))].sort(), v: (p) => p.t }, { t: "Autoria", opcoes: ["Primeiro autor", "Coautor"], v: (p) => (p.p ? "Primeiro autor" : "Coautor") }],
        colunas: [{ t: "Projeto", k: (p) => p.ident || `${p.t} ${p.n}/${p.a}`, f: (p) => { const nome = p.ident || `${p.t} ${p.n}/${p.a}`; const url = ehDep ? `https://www.camara.leg.br/propostas-legislativas/${p.id}` : p.u; return url ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(nome)}</a>` : esc(nome); } },
          { t: "Data", k: (p) => p.d, f: (p) => data(p.d) }, { t: "Ementa", k: (p) => p.e, f: (p) => `<small>${esc(p.e)}</small>` }, { t: "Situação", k: (p) => p.s, f: (p) => `<small>${esc(p.s)}</small>` }, { t: "Autoria", k: (p) => p.p, f: (p) => (p.p ? "1º autor" : "coautor") }] });
    } },
    { t: "Votos", c: (d.votos?.lista || []).length, r: async (el) => {
      const vts = await j(ehDep ? "camara/votacoes.json" : "senado/votacoes.json");
      const linhas = (d.votos?.lista || []).map(([vid, voto]) => ({ vid, voto, v: vts?.[vid] || {} }));
      el.innerHTML = `<p class="nota">Como votou em cada votação nominal: ${Object.entries(vc).sort((a, b) => b[1] - a[1]).map(([k, n]) => `<b>${esc(k || "sem registro")}</b> ${int(n)}`).join(" · ")}.${ehDep ? "" : " Siglas do Senado: P-NRV presente sem registrar voto, MIS missão, AP atividade parlamentar, LS/LP licença, NCom não compareceu."}</p><div id="t"></div>`;
      const cor = (v) => (v === "Sim" ? "ok-t" : v === "Não" ? "ruim-t" : "alerta-t");
      tabela($("#t", el), { linhas, busca: (l) => `${l.voto} ${l.v.prop || ""} ${l.v.ident || ""} ${l.v.desc || ""} ${l.v.e || ""}`, porPagina: 25, ordem: { i: 0, d: "desc" },
        filtros: [{ t: "Voto", opcoes: Object.keys(vc), v: (l) => l.voto }],
        colunas: [{ t: "Data", k: (l) => l.v.d, f: (l) => data(l.v.d) }, { t: "Matéria", k: (l) => l.v.prop || l.v.ident || "", f: (l) => `<small>${esc(l.v.prop || l.v.ident || "")}</small>` },
          { t: "O que foi votado", k: (l) => l.v.desc, f: (l) => `<small>${esc(l.v.desc || "")}</small>` }, { t: "Voto", k: (l) => l.voto, f: (l) => `<b class="${cor(l.voto)}">${esc(l.voto || "—")}</b>` },
          { t: "Placar", k: (l) => l.v.sim, f: (l) => `<small>${int(l.v.sim)} sim × ${int(l.v.nao)} não</small>` }] });
    } },
    { t: "Emendas", c: s.em ? brlc(s.emp) : "—", r: async (el) => {
      if (!s.em) { el.innerHTML = `<p class="vazio">Nenhuma emenda encontrada no Portal da Transparência com este nome.</p>`; return; }
      const e = await j(`emendas/autor/${s.em}.json`);
      paginaEmendasAutor(el, e);
    } },
  ]));
  return html;
}
rota(/^\/deputado\/(\d+)$/, (id) => paginaParlamentar("d", id));
rota(/^\/senador\/(\d+)$/, (id) => paginaParlamentar("s", id));

const corSit = { "Paga": "ok", "Paga em parte": "alerta", "Empenhada, não paga": "ruim", "Não empenhada": "" };
function paginaEmendasAutor(el, e) {
  if (!e) { el.innerHTML = `<p class="vazio">Sem dados.</p>`; return; }
  const anos = Object.entries(e.porAno || {});
  el.innerHTML = kpis([[brlc(e.emp), "empenhado (todas as emendas)", 1], [brlc(e.pago), "pago, incluindo restos a pagar"], [brlc(e.saldo), "saldo empenhado ainda não pago"], [int(e.n), "emendas"]]) +
    `<div class="grade-2"><div><h3>Por ano: empenhado × pago</h3>${barras(anos.map(([a, v]) => [a, v[0], v[1]]), { duplo: true })}<div class="legenda"><span><i style="background:var(--azul)"></i>Empenhado</span><span><i style="background:var(--verde)"></i>Pago</span></div></div>
    <div><h3>Como ler</h3><ul class="lista-simples"><li><b>Empenhado</b>: o governo reservou o dinheiro.</li><li><b>Pago</b>: o dinheiro saiu, no ano ou depois, como resto a pagar.</li><li><b>Prazo</b>: saldo que não for liquidado é bloqueado em 30 de junho do segundo ano após a inscrição em restos a pagar e cancelado no fim desse ano (Decreto 93.872/1986, art. 68). É a data em que a emenda "vence".</li></ul></div></div>
    <h3 style="margin-top:1.5rem">Emenda por emenda (desde 2019)</h3><div id="t"></div>`;
  tabela($("#t", el), { linhas: e.emendas || [], busca: (x) => x.join(" "), porPagina: 30, ordem: { i: 0, d: "desc" },
    filtros: [{ t: "Ano", opcoes: [...new Set((e.emendas || []).map((x) => x[0]))].sort().reverse(), v: (x) => x[0] }, { t: "Situação", opcoes: Object.keys(corSit), v: (x) => x[11] }, { t: "Tipo", opcoes: [...new Set((e.emendas || []).map((x) => x[1]))], v: (x) => x[1] }],
    colunas: [{ t: "Ano", k: (x) => x[0] }, { t: "Destino", k: (x) => x[3], f: (x) => `${esc(x[3])}<br><small>${esc(x[5])} · ${esc(x[1])}</small>` }, { t: "Ação", k: (x) => x[6], f: (x) => `<small>${esc(x[6])}</small>` },
      { t: "Empenhado", n: 1, k: (x) => x[7], f: (x) => brl0(x[7]) }, { t: "Pago", n: 1, k: (x) => x[9], f: (x) => brl0(x[9]) },
      { t: "Situação", k: (x) => x[11], f: (x) => `<span class="etq ${corSit[x[11]] || ""}">${esc(x[11])}</span>` },
      { t: "Saldo / prazo", n: 1, k: (x) => x[13], f: (x) => (x[13] ? `${brl0(x[13])}<br><small>vence ${data(x[12])}</small>` : "—") }] });
}

rota(/^\/emendas$/, async () => {
  const [r, autores] = await Promise.all([j("resumo.json"), j("emendas/autores.json")]);
  const em = r.emendas;
  const tipos = Object.entries(em.porTipo || {}).sort((a, b) => b[1].emp - a[1].emp);
  setTimeout(() => tabela($("#t-aut"), { linhas: autores.filter((a) => a.emp > 0), busca: (a) => a.autor, porPagina: 50, ordem: { i: 1, d: "desc" },
    filtros: [{ t: "Última emenda", opcoes: [...new Set(autores.map((a) => a.ultimoAno))].sort().reverse(), v: (a) => a.ultimoAno }],
    colunas: [{ t: "Autor", k: (a) => a.autor, f: (a) => `<a href="#/emendas/${a.slug}">${esc(a.autor)}</a>` }, { t: "Empenhado", n: 1, k: (a) => a.emp, f: (a) => brlc(a.emp) },
      { t: "Pago", n: 1, k: (a) => a.pago, f: (a) => brlc(a.pago) }, { t: "Saldo não pago", n: 1, k: (a) => a.saldo, f: (a) => brlc(a.saldo) }, { t: "Emendas", n: 1, k: (a) => a.n, f: (a) => int(a.n) }, { t: "Última", k: (a) => a.ultimoAno }] }));
  return cab("Emendas parlamentares", "Dinheiro do orçamento federal que deputados, senadores, bancadas e comissões mandam para obras e serviços. Aqui está quanto foi indicado, quanto foi pago, o que ainda está pendente e até quando.") +
    kpis([[brlc(em.saldoTotal), "empenhado e ainda não pago", 1], [int(em.total), "emendas desde 2014"], ...Object.entries(em.situacoes || {}).map(([k, v]) => [int(v), k.toLowerCase()])]) +
    `<div class="grade-2">${bloco("Por tipo", "Emenda Pix é a transferência especial: o dinheiro cai direto no caixa da prefeitura ou do estado.", barras(tipos.map(([t, v]) => [t.replace("Individual - ", "Individual: ").replace("Transferências Especiais", "Transferência especial (Pix)"), v.emp, (v.pago || 0) + (v.rpPago || 0)]), { duplo: true }))}
     ${bloco("Para que área", "Empenhado por função do orçamento, todos os anos.", barras((em.porFuncao || []).slice(0, 12)))}</div>` +
    bloco("Quem indicou", "Parlamentares, bancadas estaduais, comissões e o antigo relator-geral (orçamento secreto, até 2022).", `<div id="t-aut"></div>`) +
    `<p class="nota">Fonte: ${fonte("https://portaldatransparencia.gov.br/emendas", "Portal da Transparência – Emendas parlamentares")}</p>`;
});
rota(/^\/emendas\/([a-z0-9-]+)$/, async (s) => {
  const e = await j(`emendas/autor/${s}.json`);
  if (!e) return `<p class="vazio">Autor não encontrado.</p>`;
  setTimeout(() => paginaEmendasAutor($("#corpo"), e));
  return cab(esc(e.autor), "Emendas indicadas por este autor, com valores empenhados, pagos e o que ainda está pendente.", `<a href="#/emendas">Emendas</a> › ${esc(e.autor)}`) + `<section class="bloco" id="corpo"></section>`;
});

rota(/^\/executivo$/, async () => {
  const [r, orgaos] = await Promise.all([j("executivo/resumo.json"), j("executivo/orgaos.json")]);
  if (!r) return cab("Executivo federal", "Os dados da folha do Executivo ainda não foram gerados.");
  const fx = r.faixas || [];
  setTimeout(() => {
    tabela($("#t-org"), { linhas: orgaos || [], busca: (o) => `${o.nome} ${o.sup}`, porPagina: 40, ordem: { i: 2, d: "desc" },
      filtros: [{ t: "Ministério", opcoes: [...new Set((orgaos || []).map((o) => o.sup))].sort(), v: (o) => o.sup }],
      colunas: [{ t: "Órgão", k: (o) => o.nome, f: (o) => `<a href="#/orgao/${o.cod}">${esc(o.nome)}</a><br><small>${esc(o.sup)}</small>` }, { t: "Pessoas", n: 1, k: (o) => o.n, f: (o) => int(o.n) },
        { t: "Salários/mês", n: 1, k: (o) => o.folha, f: (o) => brlc(o.folha) }, { t: "Média", n: 1, k: (o) => o.media, f: (o) => brl0(o.media) }, { t: "Mediana", n: 1, k: (o) => o.mediana, f: (o) => brl0(o.mediana) }, { t: "Maior", n: 1, k: (o) => o.max, f: (o) => brl0(o.max) }] });
    tabela($("#t-top"), { linhas: r.maiores || [], busca: (x) => x.join(" "), porPagina: 50, ordem: { i: 4, d: "desc" },
      colunas: [{ t: "Nome", k: (x) => x[0] }, { t: "Cargo", k: (x) => x[1], f: (x) => `${esc(x[1])}${x[2] ? `<br><small>${esc(x[2])}</small>` : ""}` }, { t: "Órgão", k: (x) => x[3], f: (x) => `<small>${esc(x[3])}</small>` },
        { t: "Salário", n: 1, k: (x) => x[4], f: (x) => brl(x[4]) }, { t: "Líquido recebido", n: 1, k: (x) => x[5], f: (x) => brl(x[5]) }] });
    tabela($("#t-cargo"), { linhas: r.cargos || [], busca: (x) => x[0], porPagina: 40, ordem: { i: 1, d: "desc" },
      colunas: [{ t: "Cargo", k: (x) => x[0] }, { t: "Pessoas", n: 1, k: (x) => x[1], f: (x) => int(x[1]) }, { t: "Salário médio", n: 1, k: (x) => x[2], f: (x) => brl0(x[2]) }, { t: "Maior", n: 1, k: (x) => x[3], f: (x) => brl0(x[3]) }] });
  });
  return cab("Executivo federal", `Folha nominal dos servidores civis (SIAPE) e militares das Forças Armadas, publicada pela CGU. Meses: ${Object.entries(r.meses || {}).map(([k, v]) => `${esc(k)} ${v.slice(4)}/${v.slice(0, 4)}`).join(", ")}.`) +
    `<p class="aviso"><strong>Presidente, vice e ministros de Estado</strong> recebem ${brl(46366.19)} brutos por mês (Decreto Legislativo nº 173/2022). Os valores abaixo são o <strong>salário do mês</strong> (remuneração básica, já descontado o abate-teto). 13º, férias e atrasados aparecem separados, como "extras".</p>` +
    kpis([[int(r.pessoas), "pessoas na folha", 1], [brlc(r.folha), "folha de salários do mês"], [brlc(r.extras), "13º, férias e atrasados pagos no mês"], [int(r.acimaTeto), `com salário acima do teto (${brl(46366.19)}) mesmo após o abate-teto`], [int((orgaos || []).length), "órgãos"]]) +
    `<div class="grade-2">${bloco("Por ministério", "Salários do mês.", barras((r.porOrgaoSuperior || []).slice(0, 15).map((x) => [`${x[0] === "Sem informação" ? "Sem ministério informado" : x[0]} (${int(x[1])})`, x[2]])))}
     ${bloco("Quantos ganham quanto", "Pessoas por faixa de salário mensal.", barras(fx.map((f, i) => [`${i + 1 < fx.length ? `${brl0(f[0])} a ${brl0(fx[i + 1][0])}` : `acima de ${brl0(f[0])}`}`, f[1]]), { fmt: int }))}</div>` +
    bloco("Órgãos", "Clique num órgão para ver todas as pessoas, com cargo, função e quanto receberam.", `<div id="t-org"></div>`) +
    bloco("Os 1.000 maiores salários do mês", "Salário mensal, sem 13º nem atrasados.", `<div id="t-top"></div>`) +
    bloco("Cargos", "Salário médio e maior salário por cargo.", `<div id="t-cargo"></div>`) +
    `<p class="nota">Fonte: ${fonte("https://portaldatransparencia.gov.br/download-de-dados/servidores", "Portal da Transparência – Servidores")}</p>`;
});
rota(/^\/orgao\/([\w-]+)$/, async (cod) => {
  const o = await j(`executivo/orgao/${cod}.json`);
  if (!o) return `<p class="vazio">Órgão não encontrado.</p>`;
  const ufs = [...new Set(o.pessoas.map((p) => p[3]).filter(Boolean))].sort();
  setTimeout(() => tabela($("#t"), { linhas: o.pessoas, busca: (p) => `${p[0]} ${p[1]} ${p[2]}`, porPagina: 50, ordem: { i: 4, d: "desc" },
    filtros: [{ t: "UF", opcoes: ufs, v: (p) => p[3] }],
    colunas: [{ t: "Nome", k: (p) => p[0] }, { t: "Cargo", k: (p) => p[1], f: (p) => `${esc(p[1])}${p[2] ? `<br><small>${esc(p[2])}</small>` : ""}` }, { t: "UF", k: (p) => p[3] },
      { t: "Situação", k: (p) => p[7], f: (p) => `<small>${esc(p[7])}</small>` }, { t: "Salário", n: 1, k: (p) => p[4], f: (p) => brl(p[4]) }, { t: "13º, férias, atrasados", n: 1, k: (p) => p[8] || 0, f: (p) => brl(p[8] || 0) }, { t: "Líquido recebido", n: 1, k: (p) => p[5], f: (p) => brl(p[5]) }, { t: "Auxílios", n: 1, k: (p) => p[6], f: (p) => brl(p[6]) }] }));
  const tot = o.pessoas.reduce((a, p) => a + p[4], 0);
  return cab(esc(o.nome), `${esc(o.sup)} · ${esc(o.tipo)}`, `<a href="#/executivo">Executivo</a> › ${esc(o.nome)}`) +
    kpis([[int(o.pessoas.length), "pessoas", 1], [brlc(tot), "salários do mês"], [brl0(o.pessoas.length ? tot / o.pessoas.length : 0), "média"]]) + `<section class="bloco"><div id="t"></div></section>`;
});

rota(/^\/judiciario$/, async () => {
  const r = await j("resumo.json");
  const jd = r.judiciario;
  return cab("Judiciário", "O subsídio dos ministros do STF é o teto de todo o serviço público. Os demais magistrados federais recebem percentuais escalonados dele.") +
    kpis([[brl(jd.subsidio), "subsídio de ministro do STF", 1], [`${jd.stf.length} de 11`, "cadeiras ocupadas"], [esc(jd.presidente), "presidente do STF"]]) +
    bloco("Ministros do Supremo Tribunal Federal", esc(jd.nota), `<div class="rolagem"><table><thead><tr><th>Ministro(a)</th><th>Posse</th><th>Indicado por</th><th>Aposentadoria compulsória (75 anos)</th><th class="n">Subsídio</th></tr></thead><tbody>
      ${jd.stf.map((m) => `<tr><td><b>${esc(m.nome)}</b>${m.cargo ? ` <span class="etq ok">${esc(m.cargo)}</span>` : ""}</td><td>${data(m.posse)}</td><td>${esc(m.indicadoPor)}</td><td>${data(m.aposentadoria)}</td><td class="n">${brl(jd.subsidio)}</td></tr>`).join("")}
      ${jd.vagas.map((v) => `<tr><td colspan="5"><span class="etq alerta">Vaga</span> ${esc(v.motivo)} (desde ${data(v.desde)}). ${esc(v.situacao)}</td></tr>`).join("")}</tbody></table></div>`) +
    bloco("Tribunais superiores", "Ministros do STJ, TST e STM recebem 95% do subsídio do STF.", `<div class="rolagem"><table><thead><tr><th>Tribunal</th><th class="n">Ministros</th><th class="n">Subsídio</th><th>Transparência</th></tr></thead><tbody>
      ${jd.superiores.map((t) => `<tr><td><b>${esc(t.sigla)}</b> ${esc(t.nome)}${t.nota ? `<br><small>${esc(t.nota)}</small>` : ""}</td><td class="n">${int(t.ministros)}</td><td class="n">${t.subsidio ? brl(t.subsidio) : "—"}</td><td>${fonte(t.transparencia, "Portal")}</td></tr>`).join("")}</tbody></table></div>`) +
    `<p class="aviso"><strong>Por que não há a folha nominal do Judiciário aqui?</strong> Os tribunais publicam a remuneração de magistrados e servidores em painéis próprios, sem arquivo aberto padronizado para baixar. Consulte: ${jd.paineis.map((p) => fonte(p.url, p.nome)).join(" · ")}.</p>`;
});

rota(/^\/estados$/, async () => {
  const est = await j("estados.json");
  return cab("Estados", "Tudo o que é federal recortado por estado, mais governador e Assembleia Legislativa. Não há dados de prefeituras nem de câmaras municipais.") +
    `<section class="bloco"><div class="ufs">${est.map((e) => `<a class="uf" href="#/estado/${e.uf}"><b>${e.uf}</b><span>${esc(e.nome)}</span><span>${e.depFederais} deputados · ${e.senadores} senadores</span><span>Governador: ${e.salarioGovernador ? brl0(e.salarioGovernador) : "—"}</span></a>`).join("")}</div></section>` +
    bloco("Salário dos governadores", "Subsídio bruto mensal fixado em lei estadual.", barras([...est].sort((a, b) => (b.salarioGovernador || 0) - (a.salarioGovernador || 0)).map((e) => [`${e.nome}${e.divergencia ? " *" : ""}`, e.salarioGovernador, null, `#/estado/${e.uf}`])) +
      `<p class="nota">* Fontes divergem; veja a página do estado.</p>`);
});
rota(/^\/estado\/([A-Z]{2})$/, async (uf) => {
  const [est, deps, sens, e22, e26, gov] = await Promise.all([j("estados.json"), j("camara/deputados.json"), j("senado/senadores.json"), j(`eleicoes/2022/${uf}.json`), j(`eleicoes/2026/${uf}.json`), j("resumo.json")]);
  const e = est.find((x) => x.uf === uf);
  if (!e) return `<p class="vazio">Estado não encontrado.</p>`;
  const emUF = await j(`emendas/uf/${slug(e.nome)}.json`);
  const d = deps.filter((x) => x.uf === uf && x.ex), s = sens.filter((x) => x.uf === uf);
  const cand = (lista) => (lista || []).map((c) => `<tr><td><b>${esc(c.nome)}</b>${c.eleito ? ` <span class="etq ok">${esc(c.resultado || "Eleito")}</span>` : ""}<br><small>${esc(c.nomeCivil || "")}</small></td><td>${esc(c.partido)}</td><td class="n">${int(c.votos?.[0])}</td><td class="n">${c.votos?.[1] ? int(c.votos[1]) : "—"}</td></tr>`).join("");
  setTimeout(() => {
    tabelaParlamentares($("#t-dep"), d, "d");
    tabelaParlamentares($("#t-sen"), s, "s");
    const est22 = (e22?.cargos?.depEstadual || []).filter((c) => c.eleito), est26 = (e26?.cargos?.depEstadual || []).filter((c) => c.eleito);
    const tEst = (el, lst) => tabela(el, { linhas: lst, busca: (c) => `${c.nome} ${c.nomeCivil} ${c.partido}`, porPagina: 30, ordem: { i: 2, d: "desc" },
      colunas: [{ t: "Nome", k: (c) => c.nome, f: (c) => `<b>${esc(c.nome)}</b><br><small>${esc(c.nomeCivil)}</small>` }, { t: "Partido", k: (c) => c.partido }, { t: "Votos", n: 1, k: (c) => c.votos[0], f: (c) => int(c.votos[0]) }, { t: "Ocupação", k: (c) => c.ocupacao, f: (c) => `<small>${esc(c.ocupacao)}</small>` }] });
    if ($("#t-est22")) tEst($("#t-est22"), est22);
    if ($("#t-est26")) tEst($("#t-est26"), est26);
    if (emUF && $("#t-em")) tabela($("#t-em"), { linhas: emUF.locais, busca: (x) => x[0], porPagina: 20, ordem: { i: 1, d: "desc" },
      colunas: [{ t: "Destino", k: (x) => x[0] }, { t: "Empenhado", n: 1, k: (x) => x[1], f: (x) => brlc(x[1]) }, { t: "Pago", n: 1, k: (x) => x[2], f: (x) => brlc(x[2]) }, { t: "Emendas", n: 1, k: (x) => x[3], f: (x) => int(x[3]) }] });
  });
  const govTab = (dados, ano) => (dados?.cargos?.governador ? `<h3>${ano}</h3><div class="rolagem"><table><thead><tr><th>Candidato</th><th>Partido</th><th class="n">1º turno</th><th class="n">2º turno</th></tr></thead><tbody>${cand(dados.cargos.governador.slice(0, 8))}</tbody></table></div>` : `<p class="vazio">Sem dados do TSE de ${ano}.</p>`);
  return cab(esc(e.nome), `Governador, representantes no Congresso, Assembleia Legislativa e emendas que o estado recebeu.`, `<a href="#/estados">Estados</a> › ${esc(e.nome)}`) +
    kpis([[e.salarioGovernador ? brl(e.salarioGovernador) : "—", "salário do governador", 1], [int(d.length), "deputados federais"], [int(s.length), "senadores"],
      [int(e.depEstaduais), "deputados estaduais (eleitos em 2022)"], [brl(34774.64), "teto do deputado estadual"], [brlc(e.emendasRecebidas?.emp), "emendas empenhadas para o estado"]]) +
    (e.divergencia ? `<p class="aviso"><strong>Atenção:</strong> ${esc(e.divergencia)} Confira no portal da transparência do estado.</p>` : "") +
    bloco("Governador", "Mandato atual (eleição de 2022) e quem assume em 6 de janeiro de 2027 (eleição de 2026). Quem renunciou para concorrer foi substituído pelo vice; confira a situação atual no site do governo.",
      `<div class="grade-2"><div>${govTab(e22, 2022)}</div><div>${govTab(e26, 2026)}</div></div>`) +
    bloco("Senadores", "", `<div id="t-sen"></div>`) +
    bloco("Deputados federais", "", `<div id="t-dep"></div>`) +
    bloco("Assembleia Legislativa", `Deputados estaduais eleitos, pelos dados do TSE. Subsídio de até ${brl(34774.64)} (75% do deputado federal); gastos de gabinete e projetos ficam nos portais de cada assembleia.`,
      `<div class="grade-2"><div><h3>Mandato atual (eleitos em 2022)</h3><div id="t-est22"></div></div><div><h3>Eleitos em 2026 (posse em fevereiro de 2027)</h3><div id="t-est26"></div></div></div>`) +
    bloco("Emendas recebidas", `Para onde foi o dinheiro das emendas destinadas a ${esc(e.nome)} desde ${emUF?.desde || 2019}. ${emUF ? "" : "Sem dados."}`, `<div id="t-em"></div>` +
      (emUF ? `<h3 style="margin-top:1.5rem">Quem mais mandou</h3>${barras(emUF.autores.slice(0, 15).map((a) => [a[0], a[1], a[2], a[4] ? `#/emendas/${a[4]}` : null]), { duplo: true })}` : ""));
});

rota(/^\/eleicoes$/, async () => {
  const [r, est] = await Promise.all([j("resumo.json"), j("estados.json")]);
  const pres = (l) => (l || []).map((c) => `<tr><td><b>${esc(c.nome)}</b> ${c.eleito ? `<span class="etq ok">Eleito</span>` : ""}</td><td>${esc(c.partido)}</td><td class="n">${int(c.votos?.[0])}</td><td class="n">${c.votos?.[1] ? int(c.votos[1]) : "—"}</td></tr>`).join("");
  const t = (l) => `<div class="rolagem"><table><thead><tr><th>Candidato</th><th>Partido</th><th class="n">1º turno</th><th class="n">2º turno</th></tr></thead><tbody>${pres(l) || `<tr><td colspan="4" class="vazio">Sem dados.</td></tr>`}</tbody></table></div>`;
  return cab("Eleições", "Votos de cada candidato, pelos dados abertos do TSE. Quem está no cargo foi eleito em 2022; os eleitos em 2026 tomam posse em janeiro (Executivo) e fevereiro de 2027 (Congresso e assembleias).") +
    `<div class="grade-2">${bloco("Presidente – 2022", "", t(r.presidente2022))}${bloco("Presidente – 2026", "", t(r.presidente2026))}</div>` +
    bloco("Governadores eleitos", "", `<div class="rolagem"><table><thead><tr><th>Estado</th><th>Eleito em 2022</th><th>Eleito em 2026</th></tr></thead><tbody>${est.map((e) => `<tr><td><a href="#/estado/${e.uf}">${esc(e.nome)}</a></td><td>${e.governador2022.map((g) => `${esc(g.nome)} (${esc(g.partido)})`).join(", ") || "—"}</td><td>${e.governador2026.map((g) => `${esc(g.nome)} (${esc(g.partido)})`).join(", ") || "—"}</td></tr>`).join("")}</tbody></table></div>`) +
    `<p class="nota">Fonte: ${fonte("https://dadosabertos.tse.jus.br/", "Portal de Dados Abertos do TSE")}</p>`;
});

rota(/^\/salarios$/, async () => {
  const [r, folha] = await Promise.all([j("resumo.json"), j("senado/folha.json")]);
  setTimeout(() => {
    if (!folha) return;
    const vinc = [...new Set(folha.pessoas.map((p) => p[1]).filter(Boolean))].sort();
    tabela($("#t-sf"), { linhas: folha.pessoas, busca: (p) => `${p[0]} ${p[3] || ""} ${p[5] || ""}`, porPagina: 50, ordem: { i: 3, d: "desc" },
      filtros: [{ t: "Vínculo", opcoes: vinc, v: (p) => p[1] }, { t: "Situação", opcoes: ["ATIVO", "APOSENTADO"], v: (p) => p[2] }],
      colunas: [{ t: "Nome", k: (p) => p[0], f: (p) => `<b>${esc(p[0])}</b><br><small>${esc(p[1] || "")} ${esc(p[2] || "")}</small>` }, { t: "Cargo / função", k: (p) => p[3] || "", f: (p) => `<small>${esc(p[3] || "")}${p[4] ? `<br>${esc(p[4])}` : ""}</small>` },
        { t: "Lotação", k: (p) => p[5] || "", f: (p) => `<small>${esc(p[5] || "")}</small>` }, { t: "Bruto", n: 1, k: (p) => p[6], f: (p) => brl(p[6]) }, { t: "Líquido", n: 1, k: (p) => p[7], f: (p) => brl(p[7]) }, { t: "Auxílios", n: 1, k: (p) => p[8], f: (p) => brl(p[8]) }] });
  });
  return cab("Salários", "Quanto ganha cada cargo, e onde ver o salário de cada pessoa.") +
    bloco("Subsídio por cargo", "", `<div class="rolagem"><table><thead><tr><th>Cargo</th><th class="n">Bruto/mês</th><th class="n">Por ano (13 salários)</th><th>Base legal</th></tr></thead><tbody>${r.subsidios.map((c) => `<tr><td>${esc(c.cargo)}<br><small>${esc(c.poder)}</small></td><td class="n">${c.valor ? brl(c.valor) : "varia"}</td><td class="n">${c.valor ? brl0(c.valor * 13) : "—"}</td><td><small>${esc(c.base)}</small></td></tr>`).join("")}</tbody></table></div>`) +
    bloco("Benefícios além do salário", "", `<ul class="lista-simples">${r.beneficios.map((b) => `<li><b>${esc(b.item)}</b>: ${esc(b.valor)} <small>(${esc(b.fonte)})</small></li>`).join("")}</ul>`) +
    `<div class="grade">
      <a class="cartao" href="#/camara"><span class="t">Câmara</span><span class="k">Gabinetes</span><span class="r">Cada deputado: nome e salário de cada secretário parlamentar</span></a>
      <a class="cartao" href="#/executivo"><span class="t">Executivo</span><span class="k">Folha nominal</span><span class="r">Todos os servidores civis e militares, órgão por órgão</span></a>
      <a class="cartao" href="#/terceirizados"><span class="t">Senado</span><span class="k">Terceirizados</span><span class="r">Limpeza, copa, segurança: quem são e por qual empresa</span></a>
    </div>` +
    bloco(`Folha nominal do Senado (${esc(folha?.mes || "")})`, "Todas as pessoas pagas pelo Senado no mês: senadores, servidores efetivos, comissionados e aposentados. Busque por nome, cargo ou gabinete.", `<div id="t-sf"></div>`);
});

rota(/^\/terceirizados$/, async () => {
  const t = await j("senado/terceirizados.json");
  if (!t) return cab("Terceirizados", "Sem dados.");
  setTimeout(() => tabela($("#t"), { linhas: t.pessoas, busca: (p) => p.join(" "), porPagina: 50, ordem: { i: 0, d: "asc" },
    filtros: [{ t: "Empresa", opcoes: t.porEmpresa.map((e) => e[0]), v: (p) => p[1] }],
    colunas: [{ t: "Nome", k: (p) => p[0] }, { t: "Empresa", k: (p) => p[1], f: (p) => `<small>${esc(p[1])}</small>` }, { t: "Onde trabalha", k: (p) => p[2] || "", f: (p) => `<small>${esc(p[2] || "")}</small>` }] }));
  return cab("Terceirizados do Senado", "Quem faz limpeza, copa, recepção, segurança e manutenção é contratado por empresas. O Senado publica o nome de cada pessoa e a empresa; o salário individual é pago pela empresa e não é divulgado, só o valor do contrato.") +
    kpis([[int(t.total), "terceirizados ativos", 1], [int(t.porEmpresa.length), "empresas"]]) +
    `<div class="grade-2">${bloco("Por empresa", "", barras(t.porEmpresa.slice(0, 15), { fmt: int }))}${bloco("Por lotação", "", barras(t.porLotacao.slice(0, 15), { fmt: int }))}</div>` +
    bloco("Todas as pessoas", "", `<div id="t"></div>`) +
    `<p class="nota">Na Câmara, a lista de terceirizados é publicada em ${fonte("https://www2.camara.leg.br/transparencia/recursos-humanos/terceirizados", "Transparência da Câmara")}.</p>`;
});

rota(/^\/sobre$/, async () => cab("Fontes, método e limites", "Como cada número é obtido.") +
  bloco("Fontes", "", `<ul class="lista-simples">
    <li><b>Câmara dos Deputados</b>: ${fonte("https://dadosabertos.camara.leg.br/", "Dados Abertos")} (deputados, proposições, votações nominais, funcionários), ${fonte("https://www2.camara.leg.br/transparencia/cota-para-exercicio-da-atividade-parlamentar/dados-abertos-cota-parlamentar", "cota parlamentar")} e ${fonte("https://www2.camara.leg.br/transparencia/recursos-humanos/remuneracao", "remuneração")}.</li>
    <li><b>Senado Federal</b>: ${fonte("https://legis.senado.leg.br/dadosabertos/", "Dados Abertos Legislativos")} (senadores, matérias, votações) e ${fonte("https://adm.senado.gov.br/adm-dadosabertos/swagger-ui/index.html", "Dados Abertos Administrativos")} (folha nominal, CEAPS, terceirizados).</li>
    <li><b>Executivo e emendas</b>: ${fonte("https://portaldatransparencia.gov.br/download-de-dados", "Portal da Transparência (CGU)")}.</li>
    <li><b>Eleições</b>: ${fonte("https://dadosabertos.tse.jus.br/", "TSE")}.</li>
    <li><b>Subsídios, STF e governadores</b>: tabela mantida à mão no repositório (pasta <code>referencia/</code>), com a base legal de cada valor.</li></ul>`) +
  bloco("Limites", "", `<ul class="lista-simples">
    <li>A Câmara não publica a folha com nome. O salário de cada secretário parlamentar é o da tabela oficial do nível do cargo; auxílios ficam de fora.</li>
    <li>Terceirizados recebem da empresa contratada; o valor individual não é público.</li>
    <li>O Judiciário não tem arquivo aberto padronizado com a folha nominal. Por isso aparecem só os subsídios e os links para os painéis dos tribunais.</li>
    <li>Deputados estaduais e governadores: nomes e votos vêm do TSE; gastos e projetos de cada assembleia não entram (são 27 sistemas diferentes).</li>
    <li>O "bruto no mês" pode incluir 13º, férias e atrasados. Por isso há valores acima do teto naquele mês.</li>
    <li>Emendas são ligadas ao parlamentar pelo nome usado no Portal da Transparência. Homônimos raros podem não casar.</li></ul>`) +
  bloco("Código", "", `<p>O robô e o site são abertos. Rodam no GitHub Actions todo dia e publicam no GitHub Pages.</p>`));

/* ---------- navegação ---------- */
async function navegar() {
  const caminho = decodeURIComponent(location.hash.replace(/^#/, "") || "/");
  $$(".menu a").forEach((a) => a.classList.toggle("ativo", caminho.startsWith(a.getAttribute("href").slice(1))));
  $("#menu").classList.remove("aberto");
  for (const [re, fn] of rotas) {
    const m = caminho.match(re);
    if (m) {
      main.innerHTML = `<p class="carregando">Carregando…</p>`;
      try {
        main.innerHTML = await fn(...m.slice(1));
      } catch (e) {
        console.error(e);
        main.innerHTML = `<p class="vazio">Não foi possível montar esta página (${esc(e.message)}).</p>`;
      }
      window.scrollTo(0, 0);
      const h1 = $("h1", main);
      document.title = (h1 && caminho !== "/" ? h1.textContent + " · " : "") + "Radar Brasil";
      return;
    }
  }
  main.innerHTML = cab("Página não encontrada", `<a href="#/">Voltar ao início</a>`);
}
window.addEventListener("hashchange", navegar);

/* tema */
const tema = localStorage.getItem("tema") || (matchMedia("(prefers-color-scheme: dark)").matches ? "escuro" : "claro");
document.documentElement.dataset.theme = tema;
$("#tema").addEventListener("click", () => {
  const t = document.documentElement.dataset.theme === "escuro" ? "claro" : "escuro";
  document.documentElement.dataset.theme = t;
  localStorage.setItem("tema", t);
});
$("#abrir-menu").addEventListener("click", (e) => {
  const m = $("#menu").classList.toggle("aberto");
  e.currentTarget.setAttribute("aria-expanded", String(m));
});

/* busca */
const dlg = $("#busca"), bq = $("#busca-q"), bres = $("#busca-res");
const tipos = { d: ["Deputado(a)", (x) => `#/deputado/${x[1]}`], s: ["Senador(a)", (x) => `#/senador/${x[1]}`], e: ["Autor de emendas", (x) => `#/emendas/${x[1]}`] };
$("#abrir-busca").addEventListener("click", () => { dlg.showModal(); bq.focus(); });
document.addEventListener("keydown", (e) => { if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) { e.preventDefault(); dlg.showModal(); bq.focus(); } });
bq.addEventListener("input", async () => {
  const idx = await j("busca.json");
  const q = slug(bq.value).replace(/-/g, " ");
  if (q.length < 2 || !idx) { bres.innerHTML = ""; return; }
  const achados = idx.filter((x) => slug(x[2]).replace(/-/g, " ").includes(q)).sort((a, b) => (b[5] - a[5]) || (a[0] > b[0] ? 1 : -1)).slice(0, 30);
  bres.innerHTML = achados.map((x) => `<li><a href="${tipos[x[0]][1](x)}"><span>${esc(x[2])}</span><small>${tipos[x[0]][0]}${x[3] ? ` · ${esc(x[3])}-${esc(x[4])}` : ""}${x[0] === "d" && !x[5] ? " · fora do exercício" : ""}</small></a></li>`).join("") || `<li class="vazio">Nada encontrado.</li>`;
});
bres.addEventListener("click", (e) => { if (e.target.closest("a")) dlg.close(); });

j("resumo.json").then((r) => { if (r) $("#rodape-data").textContent = `Dados atualizados em ${data(r.atualizado)} às ${(r.atualizado || "").slice(11, 16)}.`; });
navegar();
