/*
 * Visualización interactiva del modelo trinivel protección–interdicción–restauración.
 * Lee data/results.json (generado por src/experiments.py) y no necesita servidor propio.
 *
 * Estado de la vista: variante (con o sin la dependencia A4 <- E4), presupuestos B_P y B_I,
 * paso de la reproducción (1 protección, 2 ataque, 3 cascada, 4 restauración) y periodo t.
 */
"use strict";

const S = {
  datos: null,
  variante: "base",
  BP: 80,
  BI: 140,
  paso: 1,
  t: 1,
  reproduciendo: false,
  temporizador: null,
  metrica: "valor",
  pestana: "sim",
};

const PASOS = [
  { n: 1, nombre: "Protección" },
  { n: 2, nombre: "Ataque" },
  { n: 3, nombre: "Cascada (t = 1)" },
  { n: 4, nombre: "Restauración" },
];
const NOMBRE_RED = { agua: "agua", electricidad: "electricidad" };
const ORDINAL = ["#84b9f3", "#257de0", "#0e3d7e"];               // rampa azul (pasos 250, 450, 700)
const RAMPA = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"];

// ---------------------------------------------------------------------------
// Utilidades
// ---------------------------------------------------------------------------
const $ = (s) => document.querySelector(s);
const num = (v, d = 2) =>
  v.toLocaleString("es-ES", { minimumFractionDigits: d, maximumFractionDigits: d });
const pct = (v) => `${Math.round(v * 100)} %`;
const conj = (xs) => (xs && xs.length ? `{${xs.join(", ")}}` : "∅");
const css = (v) => getComputedStyle($(".viz-root")).getPropertyValue(v).trim();
const V = () => S.datos.variantes[S.variante];
const INST = () => V().instancia;
const ESC = () => V().escenarios.find((e) => e.B_P === S.BP && e.B_I === S.BI);
const nodo = (id) => INST().nodos.find((n) => n.id === id);
const chipNodo = (id) => `<span class="chip ${nodo(id).red}">${id}</span>`;
const chips = (xs) => (xs.length ? xs.map(chipNodo).join(" ") : "ninguno");
const T = () => INST().T;

function tooltip(evento, html) {
  const tt = $("#tooltip");
  tt.innerHTML = html;
  tt.hidden = false;
  const r = tt.getBoundingClientRect();
  let x = evento.clientX + 14;
  let y = evento.clientY + 14;
  if (x + r.width > window.innerWidth - 8) x = evento.clientX - r.width - 14;
  if (y + r.height > window.innerHeight - 8) y = evento.clientY - r.height - 14;
  tt.style.left = `${x}px`;
  tt.style.top = `${y}px`;
}
const ocultarTooltip = () => { $("#tooltip").hidden = true; };

// ---------------------------------------------------------------------------
// Arranque
// ---------------------------------------------------------------------------
window.addEventListener("DOMContentLoaded", () => {
  fetch("data/results.json")
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then((datos) => {
      S.datos = datos;
      S.BP = datos.meta.base.B_P;
      S.BI = datos.meta.base.B_I;
      leerHash();
      construirControles();
      renderTodo();
      if (S.inicio) { S.paso = S.inicio.paso; S.t = Math.min(S.inicio.t, T()); actualizarSim(); }
      if (S.vistaInicial) cambiarPestana(S.vistaInicial);
    })
    .catch((err) => {
      $("#panel-sim").innerHTML =
        `<div class="tarjeta"><h3>No se pudieron cargar los datos</h3>
         <p>El navegador no deja leer <code>data/results.json</code> si se abre el archivo con doble clic.
         Sirve la carpeta con <code>python -m http.server 8000 --directory docs</code> y abre
         <code>http://localhost:8000</code>, o usa la versión publicada en GitHub Pages.</p>
         <p class="nota">Detalle: ${err}</p></div>`;
    });
});

function leerHash() {
  const p = new URLSearchParams(location.hash.slice(1));
  const bp = +p.get("bp"), bi = +p.get("bi");
  if (S.datos.meta.B_P.includes(bp)) S.BP = bp;
  if (S.datos.meta.B_I.includes(bi)) S.BI = bi;
  if (p.get("dep") === "1") S.variante = "dependencia_opcional";
  const paso = +p.get("paso"), t = +p.get("t");
  if (paso >= 1 && paso <= 4) S.inicio = { paso, t: Math.max(1, t || 1) };
  if (["sim", "rejilla", "binivel", "iter", "modelo"].includes(p.get("vista"))) S.vistaInicial = p.get("vista");
}
function escribirHash() {
  const sufijo = S.paso > 1 ? `&paso=${S.paso}${S.paso === 4 ? `&t=${S.t}` : ""}` : "";
  history.replaceState(null, "", `#bp=${S.BP}&bi=${S.BI}&dep=${S.variante === "base" ? 0 : 1}${sufijo}`);
}

function construirControles() {
  const seg = (sel, valores, actual, alElegir) => {
    const cont = $(sel);
    cont.innerHTML = "";
    valores.forEach((v) => {
      const b = document.createElement("button");
      b.textContent = v;
      b.setAttribute("role", "radio");
      b.setAttribute("aria-checked", v === actual());
      b.addEventListener("click", () => { alElegir(v); renderTodo(); });
      cont.appendChild(b);
    });
  };
  seg("#sel-bp", S.datos.meta.B_P, () => S.BP, (v) => { S.BP = v; });
  seg("#sel-bi", S.datos.meta.B_I, () => S.BI, (v) => { S.BI = v; });
  $("#sel-dep").checked = S.variante !== "base";
  $("#sel-dep").addEventListener("change", (e) => {
    S.variante = e.target.checked ? "dependencia_opcional" : "base";
    renderTodo();
  });
  $("#solver-usado").textContent = (S.datos.meta.solver || "cbc").toUpperCase();

  document.querySelectorAll(".pestanas button").forEach((b) =>
    b.addEventListener("click", () => cambiarPestana(b.dataset.pestana)));

  const pasos = $("#pasos");
  PASOS.forEach((p) => {
    const b = document.createElement("button");
    b.className = "paso";
    b.innerHTML = `<span class="num">${p.n}</span>${p.nombre}`;
    b.addEventListener("click", () => { pararReproduccion(); irAPaso(p.n); });
    pasos.appendChild(b);
  });

  $("#btn-ant").addEventListener("click", () => { pararReproduccion(); retroceder(); });
  $("#btn-sig").addEventListener("click", () => { pararReproduccion(); avanzar(); });
  $("#btn-play").addEventListener("click", alternarReproduccion);
  $("#t").addEventListener("input", (e) => { pararReproduccion(); S.paso = 4; S.t = +e.target.value; actualizarSim(); });

  document.querySelectorAll("#sel-metrica button").forEach((b) =>
    b.addEventListener("click", () => {
      S.metrica = b.dataset.metrica;
      document.querySelectorAll("#sel-metrica button").forEach((x) =>
        x.setAttribute("aria-pressed", x === b));
      renderRejilla();
    }));

  document.addEventListener("keydown", (e) => {
    if (S.pestana !== "sim" || e.target.tagName === "INPUT") return;
    if (e.key === "ArrowRight") { pararReproduccion(); avanzar(); e.preventDefault(); }
    if (e.key === "ArrowLeft") { pararReproduccion(); retroceder(); e.preventDefault(); }
    if (e.key === " ") { alternarReproduccion(); e.preventDefault(); }
  });
}

function cambiarPestana(p) {
  S.pestana = p;
  document.querySelectorAll(".pestanas button").forEach((b) =>
    b.setAttribute("aria-selected", b.dataset.pestana === p));
  document.querySelectorAll(".panel").forEach((el) => { el.hidden = el.id !== `panel-${p}`; });
  if (p !== "sim") pararReproduccion();
}

// Cambio de escenario: todo se vuelve a dibujar y la reproducción empieza en el paso 1
function renderTodo() {
  pararReproduccion();
  S.paso = 1;
  S.t = 1;
  document.querySelectorAll("#sel-bp button").forEach((b) => b.setAttribute("aria-checked", +b.textContent === S.BP));
  document.querySelectorAll("#sel-bi button").forEach((b) => b.setAttribute("aria-checked", +b.textContent === S.BI));
  $("#t").max = T();
  escribirHash();
  renderResumen();
  dibujarGrafoBase();
  dibujarPhi();
  dibujarGantt();
  actualizarSim();
  renderRejilla();
  renderBinivel();
  renderIteraciones();
  renderModelo();
}

// ---------------------------------------------------------------------------
// Resumen del escenario
// ---------------------------------------------------------------------------
function renderResumen() {
  const e = ESC();
  const recup = e.phi.total.findIndex((v, k) => e.phi.total.slice(k).every((w) => w > 0.9999));
  const fichas = [
    ["Protegidos (nivel 1)", conj(e.protegidos), `coste ${e.coste_proteccion} de ${S.BP}`],
    ["Atacados (nivel 2)", conj(e.atacados), `coste ${e.coste_ataque} de ${S.BI}`],
    ["Valor óptimo Σζ(t)", num(e.valor), "demanda no atendida acumulada"],
    ["Rendimiento en t = 1", num(e.phi.total[0]), "φ(1), justo tras el ataque"],
    ["Recuperación completa", recup >= 0 ? `t = ${recup + 1}` : "—", `horizonte T = ${T()}`],
  ];
  $("#resumen").innerHTML = fichas.map(([a, b, c], k) =>
    `<div class="ficha"><div class="titulo">${a}</div>
     <div class="valor ${k < 2 ? "pequeno" : ""}">${b}</div><div class="sub">${c}</div></div>`).join("");
}

// ---------------------------------------------------------------------------
// Grafo
// ---------------------------------------------------------------------------
const G = { w: 960, h: 470, r: 17 };
let xs, ys;

function formaNodo(tipo) {
  const r = G.r;
  if (tipo === "oferta") return `M${-r + 1},${-r + 1}h${2 * r - 2}v${2 * r - 2}h${-(2 * r - 2)}Z`;
  if (tipo === "transito") return `M0,${-r - 3}L${r + 3},0L0,${r + 3}L${-r - 3},0Z`;
  return `M${-r},0a${r},${r} 0 1,0 ${2 * r},0a${r},${r} 0 1,0 ${-2 * r},0Z`;
}
const ESCUDO = "M0,-9L8,-6L8,1C8,6 4,9 0,11C-4,9 -8,6 -8,1L-8,-6Z";
const ASPA = "M-7,-4L-4,-7L0,-3L4,-7L7,-4L3,0L7,4L4,7L0,3L-4,7L-7,4L-3,0Z";

const etiquetaDebajo = (n) => n.tipo === "transito" || (n.tipo === "oferta" && n.red === "electricidad");

function dibujarGrafoBase() {
  const inst = INST();
  const svg = d3.select("#grafo").attr("viewBox", `0 0 ${G.w} ${G.h}`);
  svg.selectAll("*").remove();
  const xMax = d3.max(inst.nodos, (n) => n.x), yMax = d3.max(inst.nodos, (n) => n.y);
  xs = d3.scaleLinear([0, xMax], [150, G.w - 150]);
  ys = d3.scaleLinear([0, yMax], [G.h - 50, 85]);
  const P = (id) => { const n = nodo(id); return [xs(n.x), ys(n.y)]; };

  const defs = svg.append("defs");
  [["flecha-dep", css("--texto-2")], ["flecha-dep-activa", css("--ataque")]].forEach(([id, c]) =>
    defs.append("marker").attr("id", id).attr("viewBox", "0 0 10 10").attr("refX", 9).attr("refY", 5)
      .attr("markerWidth", 7).attr("markerHeight", 7).attr("orient", "auto-start-reverse")
      .append("path").attr("d", "M0,0L10,5L0,10Z").attr("fill", c));

  // Títulos de las redes
  ["agua", "electricidad"].forEach((red) => {
    const ns = inst.nodos.filter((n) => n.red === red);
    svg.append("text").attr("class", "titulo-red").attr("text-anchor", "middle")
      .attr("x", (xs(d3.min(ns, (n) => n.x)) + xs(d3.max(ns, (n) => n.x))) / 2).attr("y", 28)
      .text(red === "agua" ? "Red de agua" : "Red eléctrica");
  });

  // Arcos (base) con su capacidad u_ij y una línea invisible más ancha para el ratón
  const gA = svg.append("g").attr("id", "capa-arcos");
  const arcos = gA.selectAll("g").data(inst.arcos).join("g");
  arcos.append("line").attr("class", (a) => `arco-base ${a.red}`)
    .attr("x1", (a) => P(a.i)[0]).attr("y1", (a) => P(a.i)[1])
    .attr("x2", (a) => P(a.j)[0]).attr("y2", (a) => P(a.j)[1]);
  arcos.append("text").attr("class", "capacidad").attr("text-anchor", "middle").attr("dy", "0.35em")
    .attr("x", (a) => (P(a.i)[0] + P(a.j)[0]) / 2).attr("y", (a) => (P(a.i)[1] + P(a.j)[1]) / 2)
    .text((a) => a.u);
  arcos.append("line").attr("stroke", "transparent").attr("stroke-width", 14)
    .attr("x1", (a) => P(a.i)[0]).attr("y1", (a) => P(a.i)[1])
    .attr("x2", (a) => P(a.j)[0]).attr("y2", (a) => P(a.j)[1])
    .on("mousemove", (ev, a) => tooltip(ev, htmlArco(a)))
    .on("mouseleave", ocultarTooltip);

  svg.append("g").attr("id", "capa-flujos");

  // Dependencias Psi: curva discontinua del padre al hijo
  const gD = svg.append("g").attr("id", "capa-deps");
  gD.selectAll("path").data(inst.dependencias).join("path")
    .attr("class", "dependencia")
    .attr("marker-end", "url(#flecha-dep)")
    .attr("d", (d) => {
      const [x1, y1] = P(d.padre), [x2, y2] = P(d.hijo);
      const dx = x2 - x1, dy = y2 - y1, L = Math.hypot(dx, dy);
      const ux = dx / L, uy = dy / L, s = G.r + 9;
      const a = [x1 + ux * s, y1 + uy * s], b = [x2 - ux * s, y2 - uy * s];
      const arriba = nodo(d.padre).y >= yMax / 2;
      const k = (arriba ? -0.2 : 0.2) * L * (dx >= 0 ? 1 : -1);
      const c = [(a[0] + b[0]) / 2 - uy * k, (a[1] + b[1]) / 2 + ux * k];
      return `M${a}Q${c} ${b}`;
    })
    .append("title").text((d) => `${d.hijo} depende de ${d.padre} (40)`);

  // Nodos
  const gN = svg.append("g").attr("id", "capa-nodos");
  const nodos = gN.selectAll("g").data(inst.nodos, (n) => n.id).join("g")
    .attr("class", "nodo").attr("transform", (n) => `translate(${xs(n.x)},${ys(n.y)})`)
    .on("mousemove", (ev, n) => tooltip(ev, htmlNodo(n)))
    .on("mouseleave", ocultarTooltip);
  nodos.append("circle").attr("class", "anillo-protegido").attr("r", G.r + 10).attr("opacity", 0);
  nodos.append("path").attr("class", (n) => `nodo-forma ${n.red} ${n.candidato ? "candidato" : ""}`)
    .attr("d", (n) => formaNodo(n.tipo));
  nodos.append("text").attr("class", "nodo-id").attr("text-anchor", "middle").attr("dy", "0.35em").text((n) => n.id);
  nodos.append("text").attr("class", "nodo-nombre")
    // Etiquetas: oferta a la izquierda (salvo la red de la derecha, debajo, para no chocar con la
    // red de la izquierda), demanda a la derecha y tránsito debajo
    // (la oferta eléctrica va debajo pero alineada a la derecha del nodo, para no invadir la etiqueta del tránsito vecino)
    .attr("text-anchor", (n) => (n.tipo === "oferta" ? "end" : etiquetaDebajo(n) ? "middle" : "start"))
    .attr("x", (n) => (n.tipo === "oferta" ? (etiquetaDebajo(n) ? G.r + 2 : -G.r - 10) : etiquetaDebajo(n) ? 0 : G.r + 8))
    .attr("y", (n) => (etiquetaDebajo(n) ? G.r + 18 : 0))
    .selectAll("tspan").data((n) => [n.nombre, n.tipo === "oferta" ? `S = ${n.S}` : n.tipo === "demanda" ? `d = ${n.d}` : ""])
    .join("tspan").attr("x", function () { return d3.select(this.parentNode).attr("x"); })
    .attr("dy", (_, k) => (k === 0 ? "-0.15em" : "1.2em")).text((s) => s);
  nodos.filter((n) => n.tipo === "demanda").append("text").attr("class", "servicio")
    .attr("text-anchor", "middle").attr("y", G.r + 15);
  nodos.append("path").attr("class", "escudo").attr("d", ESCUDO)
    .attr("transform", `translate(${-G.r - 6},${-G.r - 6})`).attr("opacity", 0);
  nodos.append("path").attr("class", "aspa").attr("d", ASPA)
    .attr("transform", `translate(${G.r + 5},${-G.r - 5}) scale(1.25)`).attr("opacity", 0);
  nodos.append("text").attr("class", "marca-reparado").attr("x", G.r + 2).attr("y", -G.r + 2).text("✓").attr("opacity", 0);
  const ins = nodos.append("g").attr("class", "insignia-equipo").attr("opacity", 0)
    .attr("transform", `translate(0,${-G.r - 20})`);
  ins.append("rect").attr("x", -40).attr("y", -9).attr("width", 80).attr("height", 17).attr("rx", 8);
  ins.append("text").attr("text-anchor", "middle").attr("dy", "0.35em");

  // Leyenda
  const sw = (forma, extra = "") => `<svg width="16" height="16" viewBox="-12 -12 24 24">${forma}</svg>${extra}`;
  $("#leyenda-grafo").innerHTML = [
    `<span class="item">${sw(`<path d="M-9,-9h18v18h-18Z" fill="var(--cascada)"/>`)}Oferta</span>`,
    `<span class="item">${sw(`<path d="M0,-11L11,0L0,11L-11,0Z" fill="var(--cascada)"/>`)}Tránsito</span>`,
    `<span class="item">${sw(`<circle r="9" fill="var(--cascada)"/>`)}Demanda</span>`,
    `<span class="item">${sw(`<circle r="8" fill="none" stroke="var(--texto)" stroke-width="2.6"/>`)}Candidato N′</span>`,
    `<span class="item">${sw(`<path d="${ESCUDO}" class="escudo"/>`)}Protegido</span>`,
    `<span class="item">${sw(`<path d="${ASPA}" class="aspa"/>`)}Atacado</span>`,
    `<span class="item">${sw(`<circle r="9" fill="var(--danado-fondo)" stroke="var(--ataque)" stroke-dasharray="3 2" stroke-width="2"/>`)}Dañado</span>`,
    `<span class="item">${sw(`<circle r="9" fill="var(--danado-fondo)" stroke="var(--reparando)" stroke-width="3"/>`)}En reparación</span>`,
    `<span class="item">${sw(`<circle r="9" fill="var(--cascada)"/>`)}Caído por cascada</span>`,
    `<span class="item"><svg width="26" height="10"><line x1="0" y1="5" x2="26" y2="5" class="dependencia"/></svg>Dependencia (padre → hijo)</span>`,
    `<span class="item"><svg width="26" height="10"><line x1="0" y1="5" x2="26" y2="5" stroke="var(--agua)" stroke-width="4" class="flujo"/></svg>Flujo (grosor ∝ cantidad)</span>`,
  ].join("");
}

// Índice del periodo que se muestra (null en los pasos 1 y 2: aún no hay ataque)
const tMostrado = () => (S.paso <= 2 ? null : S.paso === 3 ? 1 : S.t);

function estadoDe(id) {
  const t = tMostrado();
  return t === null ? "operativo" : ESC().estado[id][t - 1];
}

function actualizarGrafo() {
  const e = ESC();
  const t = tMostrado();
  const svg = d3.select("#grafo");
  const P = (id) => { const n = nodo(id); return [xs(n.x), ys(n.y)]; };

  const nodos = svg.select("#capa-nodos").selectAll("g.nodo");
  nodos.select(".nodo-forma").attr("class", (n) => {
    const est = estadoDe(n.id);
    const extra = ["danado", "en_reparacion", "cascada"].includes(est) ? est : "";
    return `nodo-forma ${n.red} ${n.candidato ? "candidato" : ""} ${extra}`;
  });
  nodos.select(".nodo-id").attr("class", (n) =>
    `nodo-id ${["danado", "en_reparacion"].includes(estadoDe(n.id)) ? "oscuro" : ""}`);
  const prot = (n) => e.protegidos.includes(n.id);
  nodos.select(".anillo-protegido").attr("opacity", (n) => (prot(n) ? 1 : 0));
  nodos.select(".escudo").attr("opacity", (n) => (prot(n) ? 1 : 0));
  nodos.select(".aspa").attr("opacity", (n) => {
    if (S.paso < 2 || !e.atacados.includes(n.id)) return 0;
    return S.paso === 4 && estadoDe(n.id) === "reparado" ? 0 : 1;
  });
  nodos.select(".marca-reparado").attr("opacity", (n) => (S.paso === 4 && estadoDe(n.id) === "reparado" ? 1 : 0));
  nodos.select(".insignia-equipo")
    .attr("opacity", (n) => (S.paso === 4 && estadoDe(n.id) === "en_reparacion" ? 1 : 0))
    .select("text").text((n) => {
      const c = e.calendario.find((c) => c.nodo === n.id);
      return c && S.paso === 4 ? `${c.equipo} ${S.t - c.inicio + 1}/${c.fin - c.inicio + 1}` : "";
    });
  nodos.select(".servicio")
    .attr("class", (n) => `servicio ${t !== null && e.servicio[n.id][t - 1] < 0.999 ? "falta" : ""}`)
    .text((n) => (t === null ? "" : pct(e.servicio[n.id][t - 1])));

  // Flujos del periodo mostrado: una línea por arco con flujo, en el sentido del flujo
  const flujos = t === null ? [] : Object.entries(e.flujo[t - 1]).map(([k, v]) => {
    const [i, j] = k.split("-");
    return { k, de: v >= 0 ? i : j, a: v >= 0 ? j : i, v: Math.abs(v), red: nodo(i).red };
  });
  const conFlujo = new Set(flujos.map((f) => f.k));
  svg.select("#capa-arcos").selectAll(".arco-base")
    .classed("apagado", (a) => t !== null && !conFlujo.has(`${a.i}-${a.j}`));
  svg.select("#capa-flujos").selectAll("line").data(flujos, (f) => f.k).join("line")
    .attr("class", (f) => `flujo ${f.red}`)
    .attr("x1", (f) => P(f.de)[0]).attr("y1", (f) => P(f.de)[1])
    .attr("x2", (f) => P(f.a)[0]).attr("y2", (f) => P(f.a)[1])
    .attr("stroke-width", (f) => 1.5 + (7 * f.v) / 50);

  // Una dependencia se resalta si el padre está caído en el periodo mostrado
  svg.select("#capa-deps").selectAll("path")
    .attr("class", (d) => `dependencia ${t !== null && ["danado", "en_reparacion"].includes(estadoDe(d.padre)) ? "activa" : ""}`)
    .attr("marker-end", (d) => (t !== null && ["danado", "en_reparacion"].includes(estadoDe(d.padre)) ? "url(#flecha-dep-activa)" : "url(#flecha-dep)"));
}

const ESTADO_TXT = {
  operativo: "operativo", danado: "dañado (esperando equipo)", en_reparacion: "en reparación",
  reparado: "reparado", cascada: "caído por cascada (padre dañado)",
};

function htmlNodo(n) {
  const e = ESC(), t = tMostrado();
  const filas = [`<b>${n.id} · ${n.nombre}</b>`, `<div class="fila"><span>Red / tipo</span><span>${n.red} / ${n.tipo === "transito" ? "tránsito" : n.tipo}</span></div>`];
  if (n.tipo === "oferta") filas.push(`<div class="fila"><span>Oferta máx. S</span><span>${n.S}</span></div>`);
  if (n.tipo === "demanda") filas.push(`<div class="fila"><span>Demanda d · peso w</span><span>${n.d} · ${n.w}</span></div>`);
  filas.push(`<div class="fila"><span>Grado</span><span>${n.grado}</span></div>`);
  if (n.candidato) {
    filas.push(`<div class="fila"><span>CP · CI</span><span>${n.CP} · ${n.CI}</span></div>`);
    filas.push(`<div class="fila"><span>λ → reparación</span><span>${num(n.lam, 3)} → ${n.duracion} periodos</span></div>`);
  } else filas.push(`<div class="nota">No es candidato: no se puede proteger ni atacar.</div>`);
  const padres = INST().dependencias.filter((d) => d.hijo === n.id).map((d) => d.padre);
  const hijos = INST().dependencias.filter((d) => d.padre === n.id).map((d) => d.hijo);
  if (padres.length) filas.push(`<div class="fila"><span>Depende de</span><span>${padres.join(", ")}</span></div>`);
  if (hijos.length) filas.push(`<div class="fila"><span>Padre de</span><span>${hijos.join(", ")}</span></div>`);
  if (e.protegidos.includes(n.id)) filas.push(`<div><b style="color:var(--protegido)">Protegido</b></div>`);
  if (t !== null) {
    filas.push(`<div class="fila"><span>Estado en t = ${t}</span><span>${ESTADO_TXT[estadoDe(n.id)]}</span></div>`);
    if (n.tipo === "demanda") filas.push(`<div class="fila"><span>Servicio η/d en t = ${t}</span><span>${pct(e.servicio[n.id][t - 1])}</span></div>`);
  }
  return filas.join("");
}

function htmlArco(a) {
  const t = tMostrado();
  let txt = `<b>Arco ${a.i}–${a.j}</b> (${a.red})<div class="fila"><span>Capacidad u</span><span>${a.u}</span></div>`;
  if (t !== null) {
    const v = ESC().flujo[t - 1][`${a.i}-${a.j}`] || 0;
    txt += `<div class="fila"><span>Flujo en t = ${t}</span><span>${v === 0 ? "0" : `${num(Math.abs(v), 1)} (${v > 0 ? `${a.i}→${a.j}` : `${a.j}→${a.i}`})`}</span></div>`;
  }
  return txt;
}

// ---------------------------------------------------------------------------
// Reproducción paso a paso
// ---------------------------------------------------------------------------
function irAPaso(n) { S.paso = n; if (n < 4) S.t = 1; actualizarSim(); }
function avanzar() {
  if (S.paso < 4) irAPaso(S.paso + 1);
  else if (S.t < T()) { S.t += 1; actualizarSim(); }
}
function retroceder() {
  if (S.paso === 4 && S.t > 1) { S.t -= 1; actualizarSim(); }
  else if (S.paso > 1) irAPaso(S.paso - 1);
}
function alternarReproduccion() { if (S.reproduciendo) pararReproduccion(); else reproducir(); }
function reproducir() {
  if (S.paso === 4 && S.t === T()) { S.paso = 1; S.t = 1; actualizarSim(); }
  S.reproduciendo = true;
  $("#btn-play").textContent = "❚❚ Pausa";
  const tic = () => {
    if (S.paso === 4 && S.t === T()) { pararReproduccion(); return; }
    avanzar();
    S.temporizador = setTimeout(tic, S.paso < 4 ? 1900 : 1200);
  };
  S.temporizador = setTimeout(tic, 900);
}
function pararReproduccion() {
  S.reproduciendo = false;
  clearTimeout(S.temporizador);
  const b = $("#btn-play");
  if (b) b.textContent = "▶ Reproducir";
}

function actualizarSim() {
  document.querySelectorAll(".paso").forEach((b, k) => {
    if (k + 1 === S.paso) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current");
  });
  $("#t").value = S.t;
  $("#t").disabled = S.paso < 4;
  $("#t-valor").textContent = S.paso === 3 ? 1 : S.paso === 4 ? S.t : "–";
  $("#btn-ant").disabled = S.paso === 1;
  $("#btn-sig").disabled = S.paso === 4 && S.t === T();
  actualizarGrafo();
  actualizarPhi();
  actualizarGantt();
  $("#explicacion").innerHTML = textoPaso();
  escribirHash();
}

// Texto que explica cada paso y las ecuaciones que intervienen
function textoPaso() {
  const e = ESC(), inst = INST();
  const coste = (ids, c) => ids.map((i) => `${chipNodo(i)} (${c} ${nodo(i)[c]})`).join(", ");
  if (S.paso === 1) {
    return `<h3>1. Protección (nivel 1, defensor)</h3>
      <p>Antes de la disrupción, el defensor decide qué nodos candidatos proteger con un presupuesto
      B<sub>P</sub> = ${S.BP}. Un nodo protegido (y<sub>i</sub> = 1) es <b>invulnerable</b>.</p>
      <p>${e.protegidos.length ? `Protección óptima: ${coste(e.protegidos, "CP")}; coste ${e.coste_proteccion} ≤ ${S.BP}.`
        : "Con este presupuesto no se puede proteger ningún nodo."}</p>
      <p>El defensor no decide a ciegas: <b>anticipa</b> el peor ataque y la mejor restauración posterior.
      Por eso resolver este nivel exige resolver los otros dos (min–max–min). Se probaron
      ${e.estadisticas.n_planes_proteccion} planes de protección maximales.</p>
      <div class="ecs">Ecuaciones: (3) Σ CP<sub>i</sub> y<sub>i</sub> ≤ B<sub>P</sub>; (6) y<sub>i</sub> ∈ {0, 1}.</div>`;
  }
  if (S.paso === 2) {
    return `<h3>2. Ataque (nivel 2, atacante)</h3>
      <p>Conociendo la protección, el atacante elige con B<sub>I</sub> = ${S.BI} el ataque que <b>maximiza</b>
      la pérdida acumulada Σζ(t) que quedará después de la mejor restauración del defensor.</p>
      <p>${e.atacados.length ? `Peor ataque: ${coste(e.atacados, "CI")}; coste ${e.coste_ataque} ≤ ${S.BI}.`
        : "El atacante no puede dañar nada: lo que podría pagar está protegido."}</p>
      <p>Un nodo atacado sólo queda dañado si no está protegido: F<sub>i</sub> = z<sub>i</sub>(1 − y<sub>i</sub>).
      El atacante no malgasta presupuesto en nodos protegidos.</p>
      <div class="ecs">Ecuaciones: (4) Σ CI<sub>i</sub> z<sub>i</sub> ≤ B<sub>I</sub>; (8) z<sub>i</sub> ∈ {0, 1};
      (10) → (54)–(56) linealización de F<sub>i</sub>.</div>`;
  }
  const t = tMostrado();
  const k = t - 1;
  const cas = inst.nodos.filter((n) => e.estado[n.id][k] === "cascada").map((n) => n.id);
  const padresDe = (id) => inst.dependencias.filter((d) => d.hijo === id).map((d) => d.padre);
  const sinServicio = inst.nodos.filter((n) => n.tipo === "demanda" && e.servicio[n.id][k] < 0.999)
    .map((n) => `${chipNodo(n.id)} ${pct(e.servicio[n.id][k])}`);
  const rend = `φ(${t}) = <b>${num(e.phi.total[k])}</b> (agua ${num(e.phi.agua[k])}; electricidad ${num(e.phi.electricidad[k])}),
     es decir ζ(${t}) = ${num(e.zeta[k])}.`;
  if (S.paso === 3) {
    return `<h3>3. Daño y cascada (t = 1)</h3>
      <p>En t = 1 todavía no ha dado tiempo a reparar nada (18): los nodos dañados ${chips(e.atacados)} no funcionan
      y sus arcos no pueden llevar flujo (25)–(26).</p>
      <p>${cas.length ? `Además caen <b>por interdependencia</b>: ${cas.map((c) => `${chipNodo(c)} (su padre ${padresDe(c).map(chipNodo).join(", ")} está dañado)`).join("; ")}.
        Ningún arco que toque un hijo puede llevar flujo mientras su padre no funcione (40).`
        : "No hay caídas en cascada: ningún nodo dañado es padre de un nodo de la otra red."}</p>
      <p>Rendimiento inmediato: ${rend}</p>
      <p>${sinServicio.length ? `Demanda no atendida del todo: ${sinServicio.join(", ")}.` : "Toda la demanda sigue atendida."}</p>
      <div class="ecs">Ecuaciones: (13)–(14) α<sub>i</sub> = 1 − F<sub>i</sub>; (18) β<sub>i1</sub> = 0; (19)–(23) flujo;
      (25)–(26) extremos operativos; (40) interdependencia; (1) ζ(t).</div>`;
  }
  // Paso 4: restauración en el periodo t
  const trabajando = e.calendario.filter((c) => c.inicio <= t && t <= c.fin);
  const ocupados = new Set(trabajando.map((c) => c.equipo));
  const libres = Object.values(inst.equipos).flat().filter((q) => !ocupados.has(q));
  const vuelven = e.calendario.filter((c) => c.fin === t - 1).map((c) => c.nodo);
  const recuperanCascada = t > 1 ? inst.nodos.filter((n) => e.estado[n.id][k - 1] === "cascada" && e.estado[n.id][k] !== "cascada").map((n) => n.id) : [];
  const esperando = inst.nodos.filter((n) => e.estado[n.id][k] === "danado").map((n) => n.id);
  const acumulado = d3.sum(e.zeta.slice(0, t));
  const lista = [];
  trabajando.forEach((c) => lista.push(`El equipo <b>${c.equipo}</b> repara ${chipNodo(c.nodo)}: periodo ${t - c.inicio + 1} de ${c.fin - c.inicio + 1} (⌈1/λ⌉ = ${nodo(c.nodo).duracion}).`));
  vuelven.forEach((i) => lista.push(`${chipNodo(i)} <b>vuelve a funcionar</b>: su reparación terminó en t = ${t - 1} (58).`));
  recuperanCascada.forEach((i) => lista.push(`${chipNodo(i)} recupera el servicio porque su padre ya funciona (40).`));
  if (esperando.length) lista.push(`Esperan equipo: ${chips(esperando)}.`);
  if (cas.length) lista.push(`Siguen caídos por cascada: ${chips(cas)}.`);
  libres.forEach((q) => lista.push(`El equipo ${q} no tiene trabajo en este periodo.`));
  const orden = e.calendario.length ? e.calendario.map((c) => c.nodo).join(" → ") : null;
  return `<h3>4. Restauración: t = ${t} (nivel 3, defensor)</h3>
    ${orden ? `<p>Orden de reparación óptimo: <b>${orden}</b>. El modelo elige el orden que minimiza la pérdida acumulada, no el más corto ni el del nodo más grande.</p>` : "<p>No hay nada que reparar.</p>"}
    <ul>${lista.map((l) => `<li>${l}</li>`).join("")}</ul>
    <p>${rend}</p>
    <p>${sinServicio.length ? `Demanda no atendida del todo: ${sinServicio.join(", ")}.` : "Toda la demanda está atendida."}</p>
    <p>Pérdida acumulada hasta t = ${t}: Σ<sub>s≤${t}</sub> ζ(s) = ${num(acumulado)} de ${num(e.valor)}.</p>
    <div class="ecs">Ecuaciones: (30) sin interrupciones; (31)–(32) ⌈1/λ<sub>i</sub>⌉ periodos de trabajo; (36), (38) un equipo por nodo;
    (39) un nodo por equipo y periodo; (58) reactivación; (19)–(23), (25)–(26), (40) flujo; (1)–(2) objetivo.</div>`;
}

// ---------------------------------------------------------------------------
// Curva de rendimiento phi(t) con la pérdida zeta(t) sombreada
// ---------------------------------------------------------------------------
const F = { w: 640, h: 260, m: { l: 42, r: 14, t: 10, b: 34 } };
let fx, fy;

function dibujarPhi() {
  const e = ESC();
  const svg = d3.select("#phi").attr("viewBox", `0 0 ${F.w} ${F.h}`);
  svg.selectAll("*").remove();
  fx = d3.scaleLinear([0, T()], [F.m.l, F.w - F.m.r]);
  fy = d3.scaleLinear([0, 1.04], [F.h - F.m.b, F.m.t]);
  svg.append("g").attr("class", "lineas-rejilla").attr("transform", `translate(${F.m.l},0)`)
    .call(d3.axisLeft(fy).ticks(5).tickSize(-(F.w - F.m.l - F.m.r)).tickFormat(""));
  svg.append("g").attr("class", "eje").attr("transform", `translate(0,${F.h - F.m.b})`)
    .call(d3.axisBottom(fx).ticks(T()).tickFormat(d3.format("d")));
  svg.append("g").attr("class", "eje").attr("transform", `translate(${F.m.l},0)`)
    .call(d3.axisLeft(fy).ticks(5).tickFormat((v) => num(v, 1)));
  svg.append("text").attr("class", "titulo-eje").attr("x", F.w - F.m.r).attr("y", F.h - 4).attr("text-anchor", "end").text("periodo t");

  // Barras de pérdida: una por periodo, de altura zeta(t), colgando de 1. Su suma es (2).
  const bw = (fx(1) - fx(0)) * 0.84;
  svg.append("g").attr("id", "barras-perdida").selectAll("rect").data(e.zeta).join("rect")
    .attr("class", "perdida").attr("x", (_, k) => fx(k + 1) - bw / 2).attr("width", bw)
    .attr("y", fy(1)).attr("height", (z) => fy(1 - z) - fy(1));

  const series = [
    { clave: "agua", color: css("--agua"), nombre: "φ agua", disc: null },
    { clave: "electricidad", color: css("--electricidad"), nombre: "φ electricidad", disc: null },
    { clave: "total", color: css("--total"), nombre: "φ total (ponderado)", disc: "6 4" },
  ];
  const linea = d3.line().x((_, k) => fx(k)).y((v) => fy(v));
  series.forEach((s) => {
    const vals = [1, ...e.phi[s.clave]];
    svg.append("path").attr("class", "linea").attr("d", linea(vals)).attr("stroke", s.color)
      .attr("stroke-dasharray", s.disc);
    svg.append("g").selectAll("circle").data(vals).join("circle").attr("class", "punto")
      .attr("cx", (_, k) => fx(k)).attr("cy", (v) => fy(v)).attr("r", 4).attr("fill", s.color);
  });
  svg.append("line").attr("id", "marcador-t").attr("class", "marcador-t")
    .attr("y1", fy(1.04)).attr("y2", fy(0));

  // Capa para el ratón: tooltip con los valores y clic para ir a ese periodo
  svg.append("rect").attr("class", "zona-raton").attr("x", F.m.l).attr("y", F.m.t)
    .attr("width", F.w - F.m.l - F.m.r).attr("height", F.h - F.m.t - F.m.b)
    .on("mousemove", function (ev) {
      const [mx] = d3.pointer(ev, this);
      const t = Math.max(0, Math.min(T(), Math.round(fx.invert(mx))));
      const fila = (n, v) => `<div class="fila"><span>${n}</span><span>${num(v)}</span></div>`;
      tooltip(ev, t === 0 ? "<b>t = 0</b> (antes de la disrupción): φ = 1"
        : `<b>t = ${t}</b>${fila("φ agua", e.phi.agua[t - 1])}${fila("φ electricidad", e.phi.electricidad[t - 1])}${fila("φ total", e.phi.total[t - 1])}${fila("ζ(t)", e.zeta[t - 1])}<div class="nota">Clic para ver este periodo</div>`);
    })
    .on("mouseleave", ocultarTooltip)
    .on("click", function (ev) {
      const [mx] = d3.pointer(ev, this);
      const t = Math.round(fx.invert(mx));
      if (t >= 1 && t <= T()) { pararReproduccion(); S.paso = 4; S.t = t; actualizarSim(); }
    });

  $("#suma-zeta").textContent = `· Σζ(t) = ${num(e.valor)}`;
  $("#leyenda-phi").innerHTML = series.map((s) =>
    `<span class="item"><svg width="26" height="10"><line x1="0" y1="5" x2="26" y2="5" stroke="${s.color}" stroke-width="2.5" ${s.disc ? `stroke-dasharray="${s.disc}"` : ""}/></svg>${s.nombre}</span>`).join("")
    + `<span class="item"><svg width="14" height="14"><rect width="14" height="14" class="perdida"/></svg>pérdida ζ(t) (su suma es la función objetivo)</span>`;
}

function actualizarPhi() {
  const t = tMostrado();
  d3.select("#marcador-t").attr("opacity", t === null ? 0 : 1)
    .attr("x1", fx(t || 0)).attr("x2", fx(t || 0));
  d3.select("#barras-perdida").selectAll("rect").attr("class", (_, k) => `perdida ${t === k + 1 ? "actual" : ""}`);
}

// ---------------------------------------------------------------------------
// Diagrama de Gantt de los equipos
// ---------------------------------------------------------------------------
const GA = { w: 460, fila: 40, m: { l: 92, r: 12, t: 8, b: 30 } };
let gx;

function dibujarGantt() {
  const e = ESC(), inst = INST();
  const equipos = Object.values(inst.equipos).flat();
  const h = GA.m.t + GA.fila * equipos.length + GA.m.b;
  const svg = d3.select("#gantt").attr("viewBox", `0 0 ${GA.w} ${h}`);
  svg.selectAll("*").remove();
  gx = d3.scaleLinear([0.5, T() + 0.5], [GA.m.l, GA.w - GA.m.r]);
  const gy = (q) => GA.m.t + GA.fila * equipos.indexOf(q);
  svg.append("g").attr("class", "lineas-rejilla").attr("transform", `translate(0,${h - GA.m.b})`)
    .call(d3.axisBottom(gx).ticks(T()).tickSize(-(h - GA.m.b - GA.m.t)).tickFormat(""));
  svg.append("g").attr("class", "eje").attr("transform", `translate(0,${h - GA.m.b})`)
    .call(d3.axisBottom(gx).ticks(T()).tickFormat(d3.format("d")));
  svg.append("g").selectAll("text").data(equipos).join("text").attr("class", "titulo-eje")
    .attr("x", GA.m.l - 8).attr("y", (q) => gy(q) + GA.fila / 2).attr("dy", "0.35em").attr("text-anchor", "end")
    .text((q) => q);
  const barras = svg.append("g").selectAll("g").data(e.calendario).join("g").attr("class", "barra-gantt")
    .on("mousemove", (ev, c) => tooltip(ev, `<b>${c.equipo} repara ${c.nodo}</b><div class="fila"><span>Periodos</span><span>${c.inicio}–${c.fin}</span></div><div class="fila"><span>Operativo desde</span><span>t = ${c.fin + 1}</span></div>`))
    .on("mouseleave", ocultarTooltip);
  barras.append("rect").attr("x", (c) => gx(c.inicio - 0.5) + 1).attr("width", (c) => gx(c.fin + 0.5) - gx(c.inicio - 0.5) - 2)
    .attr("y", (c) => gy(c.equipo) + 8).attr("height", GA.fila - 16).attr("rx", 4)
    .attr("fill", (c) => css(`--${c.red}`));
  barras.append("text").attr("x", (c) => (gx(c.inicio - 0.5) + gx(c.fin + 0.5)) / 2)
    .attr("y", (c) => gy(c.equipo) + GA.fila / 2).attr("dy", "0.35em").attr("text-anchor", "middle").text((c) => c.nodo);
  if (!e.calendario.length) {
    svg.append("text").attr("class", "titulo-eje").attr("x", (GA.m.l + GA.w) / 2).attr("y", GA.m.t + GA.fila)
      .attr("text-anchor", "middle").text("Sin reparaciones: no hay nodos dañados");
  }
  svg.append("line").attr("id", "gantt-t").attr("class", "marcador-t").attr("y1", GA.m.t).attr("y2", h - GA.m.b);
}

function actualizarGantt() {
  const t = tMostrado();
  d3.select("#gantt-t").attr("opacity", S.paso === 4 ? 1 : 0).attr("x1", gx(t || 1)).attr("x2", gx(t || 1));
}

// ---------------------------------------------------------------------------
// Pestaña: rejilla de presupuestos (Tablas 8 y 9)
// ---------------------------------------------------------------------------
function renderRejilla() {
  const BPs = S.datos.meta.B_P, BIs = S.datos.meta.B_I;
  const valor = (e) => (S.metrica === "valor" ? e.valor : e.phi.total[0]);
  const escs = V().escenarios;
  const W = 560, H = 360, m = { l: 70, r: 10, t: 10, b: 48 };
  const svg = d3.select("#mapa").attr("viewBox", `0 0 ${W} ${H}`);
  svg.selectAll("*").remove();
  const x = d3.scaleBand(BIs, [m.l, W - m.r]).padding(0.04);
  const y = d3.scaleBand(BPs, [m.t, H - m.b]).padding(0.04);
  const ext = d3.extent(escs, valor);
  const color = d3.scaleSequential(d3.interpolateRgbBasis(RAMPA)).domain(ext);
  const celdas = svg.selectAll("g.celda").data(escs).join("g")
    .attr("class", (e) => `celda ${e.B_P === S.BP && e.B_I === S.BI ? "seleccionada" : ""}`)
    .on("mousemove", (ev, e) => tooltip(ev, `<b>B<sub>P</sub> = ${e.B_P}, B<sub>I</sub> = ${e.B_I}</b>
        <div class="fila"><span>Σζ(t)</span><span>${num(e.valor)}</span></div>
        <div class="fila"><span>φ(1)</span><span>${num(e.phi.total[0])}</span></div>
        <div class="fila"><span>Protegidos</span><span>${conj(e.protegidos)}</span></div>
        <div class="fila"><span>Atacados</span><span>${conj(e.atacados)}</span></div>
        <div class="nota">Clic para simular este escenario</div>`))
    .on("mouseleave", ocultarTooltip)
    .on("click", (_, e) => { ocultarTooltip(); S.BP = e.B_P; S.BI = e.B_I; renderTodo(); cambiarPestana("sim"); });
  celdas.append("rect").attr("x", (e) => x(e.B_I)).attr("y", (e) => y(e.B_P))
    .attr("width", x.bandwidth()).attr("height", y.bandwidth()).attr("rx", 4).attr("fill", (e) => color(valor(e)));
  celdas.append("text").attr("x", (e) => x(e.B_I) + x.bandwidth() / 2).attr("y", (e) => y(e.B_P) + y.bandwidth() / 2)
    .attr("dy", "0.35em").attr("text-anchor", "middle")
    .attr("fill", (e) => ((valor(e) - ext[0]) / (ext[1] - ext[0] || 1) > 0.5 ? "#fff" : "#191919"))
    .text((e) => num(valor(e)));
  svg.append("g").attr("class", "eje").attr("transform", `translate(0,${H - m.b})`).call(d3.axisBottom(x).tickSize(0)).select(".domain").remove();
  svg.append("g").attr("class", "eje").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(y).tickSize(0)).select(".domain").remove();
  svg.append("text").attr("class", "titulo-eje").attr("x", (m.l + W) / 2).attr("y", H - 8).attr("text-anchor", "middle").text("Presupuesto de ataque B_I");
  svg.append("text").attr("class", "titulo-eje").attr("transform", `translate(14,${(H - m.b) / 2}) rotate(-90)`).attr("text-anchor", "middle").text("Presupuesto de protección B_P");

  $("#titulo-rejilla").textContent = S.metrica === "valor"
    ? "Valor óptimo Σζ(t) por escenario (más oscuro = más pérdida)"
    : "Rendimiento justo tras el ataque, φ(1) (más oscuro = mejor rendimiento)";
  const e = (bp, bi) => escs.find((s) => s.B_P === bp && s.B_I === bi);
  const ej = e(0, 140), ej2 = e(40, 140);
  $("#texto-rejilla").innerHTML = S.metrica === "valor"
    ? `<p>Cada celda es un escenario resuelto con el modelo trinivel completo. Haz clic en una para verla paso a paso.</p>
       <p>Con B<sub>P</sub> fijo, la pérdida <b>crece</b> al aumentar B<sub>I</sub>; con B<sub>I</sub> fijo, <b>disminuye</b> al aumentar B<sub>P</sub> (como en la Tabla 8 y la Figura 5 del artículo).</p>
       <p>Con B<sub>P</sub> = 160 el valor con B<sub>I</sub> = 210 y 280 es el mismo (${num(e(160, 210).valor)}): la protección deja al atacante sin nada mejor que atacar.</p>`
    : `<p>φ(1) mide el golpe inmediato, antes de reparar nada.</p>
       <p>Proteger más <b>no siempre</b> mejora φ(1): con B<sub>I</sub> = 140, pasar de B<sub>P</sub> = 0 a 40 baja φ(1) de ${num(ej.phi.total[0])} a ${num(ej2.phi.total[0])},
       aunque la pérdida acumulada mejora de ${num(ej.valor)} a ${num(ej2.valor)}.</p>
       <p>Atacante y defensor optimizan la <b>suma</b> en el tiempo, no el instante del ataque (Tabla 9 del artículo).</p>`;
}

// ---------------------------------------------------------------------------
// Pestaña: binivel frente a trinivel (Tabla 10)
// ---------------------------------------------------------------------------
function renderBinivel() {
  const filas = V().comparacion_binivel;
  const claves = [
    ["valor_sin_proteccion", "(a) Sin protección"],
    ["valor_binivel", "(b) Protección binivel"],
    ["valor_trinivel", "(c) Protección trinivel"],
  ];
  const W = 1100, H = 360, m = { l: 46, r: 10, t: 24, b: 52 };
  const svg = d3.select("#barras-binivel").attr("viewBox", `0 0 ${W} ${H}`);
  svg.selectAll("*").remove();
  const x0 = d3.scaleBand(filas.map((f) => f.B_I), [m.l, W - m.r]).padding(0.25);
  const x1 = d3.scaleBand(claves.map((c) => c[0]), [0, x0.bandwidth()]).padding(0.08);
  const y = d3.scaleLinear([0, d3.max(filas, (f) => f.valor_sin_proteccion) * 1.12], [H - m.b, m.t]);
  svg.append("g").attr("class", "lineas-rejilla").attr("transform", `translate(${m.l},0)`)
    .call(d3.axisLeft(y).ticks(5).tickSize(-(W - m.l - m.r)).tickFormat(""));
  svg.append("g").attr("class", "eje").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(5).tickFormat((v) => num(v, 0)));
  svg.append("g").attr("class", "eje").attr("transform", `translate(0,${H - m.b})`)
    .call(d3.axisBottom(x0).tickFormat((b) => `B_I = ${b}`));
  svg.append("g").selectAll("text").data(filas).join("text").attr("class", "titulo-eje")
    .attr("x", (f) => x0(f.B_I) + x0.bandwidth() / 2).attr("y", H - m.b + 32).attr("text-anchor", "middle")
    .text((f) => `(B_P = ${f.B_P})`);
  const g = svg.append("g").selectAll("g").data(filas).join("g").attr("transform", (f) => `translate(${x0(f.B_I)},0)`);
  claves.forEach(([cl, nombre], k) => {
    const b = g.append("g")
      .on("mousemove", (ev, f) => tooltip(ev, `<b>B<sub>I</sub> = ${f.B_I} · ${nombre}</b><div class="fila"><span>Σζ(t)</span><span>${num(f[cl])}</span></div>`))
      .on("mouseleave", ocultarTooltip);
    b.append("rect").attr("x", x1(cl)).attr("width", x1.bandwidth()).attr("y", (f) => y(f[cl]))
      .attr("height", (f) => y(0) - y(f[cl])).attr("rx", 3).attr("fill", ORDINAL[k]);
    b.append("text").attr("class", "titulo-eje").attr("x", x1(cl) + x1.bandwidth() / 2).attr("y", (f) => y(f[cl]) - 4)
      .attr("text-anchor", "middle").style("fill", "var(--texto)").text((f) => num(f[cl]));
  });
  $("#leyenda-binivel").innerHTML = claves.map(([, n], k) =>
    `<span class="item"><svg width="14" height="14"><rect width="14" height="14" rx="3" fill="${ORDINAL[k]}"/></svg>${n}</span>`).join("");

  const mejora = (f) => (f.valor_binivel > 0 ? (1 - f.valor_trinivel / f.valor_binivel) : 0);
  $("#tabla-binivel").innerHTML = `<thead><tr><th>B<sub>I</sub></th><th class="num">B<sub>P</sub></th>
      <th>(a) peor ataque</th><th class="num">Σζ</th>
      <th>(b) protege</th><th>ataque</th><th class="num">Σζ</th>
      <th>(c) protege</th><th>ataque</th><th class="num">Σζ</th><th class="num">(c) frente a (b)</th></tr></thead>
    <tbody>${filas.map((f) => `<tr><td>${f.B_I}</td><td class="num">${f.B_P}</td>
      <td>${conj(f.ataque_sin_proteccion)}</td><td class="num">${num(f.valor_sin_proteccion)}</td>
      <td>${conj(f.proteccion_binivel)}</td><td>${conj(f.ataque_binivel)}</td><td class="num">${num(f.valor_binivel)}</td>
      <td>${conj(f.proteccion_trinivel)}</td><td>${conj(f.ataque_trinivel)}</td><td class="num">${num(f.valor_trinivel)}</td>
      <td class="num">${mejora(f) > 1e-9 ? `−${Math.round(mejora(f) * 100)} %` : "igual"}</td></tr>`).join("")}</tbody>`;
}

// ---------------------------------------------------------------------------
// Pestaña: iteraciones del algoritmo (Tabla 6)
// ---------------------------------------------------------------------------
function renderIteraciones() {
  const e = ESC();
  const its = e.iteraciones;
  let anterior = Infinity;
  $("#tabla-iter").innerHTML = `<thead><tr><th class="num">Paso</th><th>Protegidos (RPP)</th><th>Peor ataque (Alg. 2)</th>
      <th class="num">Valor RRP</th><th class="num">Cota superior P̄</th><th class="num">Iter. Alg. 2</th></tr></thead>
    <tbody>${its.map((it) => {
      if (it.protegidos === null) return `<tr class="fin"><td class="num">${it.paso}</td><td colspan="5">El RPP es infactible: ninguna protección cubre todos los cortes → fin. Óptimo = ${num(it.cota_superior)}</td></tr>`;
      const mejora = it.cota_superior < anterior - 1e-9;
      anterior = it.cota_superior;
      return `<tr class="${mejora ? "mejora" : ""}"><td class="num">${it.paso}</td><td>${conj(it.protegidos)}</td><td>${conj(it.atacados)}</td>
        <td class="num">${num(it.valor, 3)}</td><td class="num">${num(it.cota_superior, 3)}</td><td class="num">${it.iter_interdiccion}</td></tr>`;
    }).join("")}</tbody>`;

  const datos = its.filter((it) => it.protegidos !== null);
  const W = 460, H = 250, m = { l: 44, r: 12, t: 12, b: 34 };
  const svg = d3.select("#cota").attr("viewBox", `0 0 ${W} ${H}`);
  svg.selectAll("*").remove();
  if (!datos.length) { $("#texto-iter").innerHTML = "<p>Con este presupuesto se puede proteger todo: el algoritmo termina en el paso 1 con valor 0.</p>"; return; }
  const x = d3.scaleLinear([1, Math.max(2, d3.max(datos, (d) => d.paso))], [m.l, W - m.r]);
  const y = d3.scaleLinear([0, d3.max(datos, (d) => d.valor) * 1.1], [H - m.b, m.t]);
  svg.append("g").attr("class", "lineas-rejilla").attr("transform", `translate(${m.l},0)`)
    .call(d3.axisLeft(y).ticks(5).tickSize(-(W - m.l - m.r)).tickFormat(""));
  svg.append("g").attr("class", "eje").attr("transform", `translate(0,${H - m.b})`)
    .call(d3.axisBottom(x).ticks(Math.min(12, datos.length)).tickFormat(d3.format("d")));
  svg.append("g").attr("class", "eje").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(5).tickFormat((v) => num(v, 1)));
  svg.append("text").attr("class", "titulo-eje").attr("x", W - m.r).attr("y", H - 4).attr("text-anchor", "end").text("paso del Algoritmo 1");
  svg.append("path").attr("class", "linea").attr("stroke", css("--acento"))
    .attr("d", d3.line().curve(d3.curveStepAfter).x((d) => x(d.paso)).y((d) => y(d.cota_superior))(datos));
  svg.append("g").selectAll("circle").data(datos).join("circle").attr("class", "punto")
    .attr("cx", (d) => x(d.paso)).attr("cy", (d) => y(d.valor)).attr("r", 4.5).attr("fill", css("--texto-2"))
    .on("mousemove", (ev, d) => tooltip(ev, `<b>Paso ${d.paso}</b><div class="fila"><span>Protegidos</span><span>${conj(d.protegidos)}</span></div><div class="fila"><span>Peor ataque</span><span>${conj(d.atacados)}</span></div><div class="fila"><span>Valor</span><span>${num(d.valor, 3)}</span></div><div class="fila"><span>Cota superior</span><span>${num(d.cota_superior, 3)}</span></div>`))
    .on("mouseleave", ocultarTooltip);
  $("#leyenda-cota").innerHTML = `<span class="item"><svg width="26" height="10"><line x1="0" y1="5" x2="26" y2="5" stroke="${css("--acento")}" stroke-width="2.5"/></svg>Cota superior P̄ (mejor protección hasta ese paso)</span>
    <span class="item"><svg width="12" height="12"><circle cx="6" cy="6" r="5" fill="${css("--texto-2")}"/></svg>Peor caso de la protección propuesta</span>`;
  const optimo = datos.find((d) => Math.abs(d.valor - e.valor_descomposicion) < 1e-9 && Math.abs(d.cota_superior - e.valor_descomposicion) < 1e-9);
  $("#texto-iter").innerHTML = `<p>En cada paso, el <b>Algoritmo 2</b> (RIP + RRP) calcula el peor ataque contra la protección propuesta; ese valor es una cota superior del óptimo.
      Después se añade al RPP el corte supervalido Σ<sub>i ∈ Z*</sub> y<sub>i</sub> ≥ 1 (proteger al menos un nodo de ese ataque) y el RPP propone otra protección,
      maximizando W·(protegidos que habían sido atacados) + (otros protegidos), con W = ${INST().W}.</p>
    <p>La mejor protección aparece en el paso ${optimo ? optimo.paso : "—"}; el algoritmo termina cuando el RPP se vuelve infactible, en el paso ${its[its.length - 1].paso}.
      Resultado: ${conj(e.protegidos_descomposicion)} con valor ${num(e.valor_descomposicion)}, igual que la enumeración exhaustiva (${num(e.valor)}).</p>
    ${conj(e.protegidos_descomposicion) !== conj(e.protegidos) ? `<p><b>Empate:</b> la enumeración se queda con ${conj(e.protegidos)}, que tiene el mismo valor óptimo. Ambas son soluciones óptimas; el resto de la web muestra la de la enumeración.</p>` : ""}
    <p class="nota">La columna «Iter. Alg. 2» es igual en todos los pasos: el Algoritmo 2 sólo termina cuando su RIP es infactible, es decir, después de recorrer todos los ataques maximales
      (los cortes Σ<sub>i ∉ Z<sup>s</sup></sub> z<sub>i</sub> ≥ 1 sólo excluyen subconjuntos de ataques ya vistos). Gracias a la caché, cada conjunto dañado se resuelve con el RRP una sola vez.</p>`;
}

// ---------------------------------------------------------------------------
// Pestaña: instancia y modelo
// ---------------------------------------------------------------------------
function renderModelo() {
  const inst = INST();
  const cands = inst.nodos.filter((n) => n.candidato);
  $("#tabla-candidatos").innerHTML = `<thead><tr><th>Nodo</th><th>Red</th><th>Tipo</th><th>Nombre</th><th class="num">Grado</th>
      <th class="num">CP</th><th class="num">CI</th><th class="num">λ</th><th class="num">⌈1/λ⌉</th><th>Padre de</th></tr></thead>
    <tbody>${cands.map((n) => `<tr><td>${chipNodo(n.id)}</td><td>${n.red}</td><td>${n.tipo === "transito" ? "tránsito" : n.tipo}</td><td>${n.nombre}</td>
      <td class="num">${n.grado}</td><td class="num">${n.CP}</td><td class="num">${n.CI}</td><td class="num">${num(n.lam, 3)}</td>
      <td class="num">${n.duracion}</td><td>${inst.dependencias.filter((d) => d.padre === n.id).map((d) => d.hijo).join(", ") || "—"}</td></tr>`).join("")}</tbody>`;
  const pesos = [...new Set(inst.nodos.filter((n) => n.tipo === "demanda").map((n) => `${n.red}: w = ${n.w}`))].join("; ");
  $("#nota-instancia").innerHTML = `Semilla ${inst.semilla}: CP ~ U(20, 40), CI ~ U(50, 70), λ ~ U(0,1; 1). Horizonte T = ${inst.T}; un equipo por red
    (${Object.values(inst.equipos).flat().join(", ")}); pesos ${pesos}. Dependencias: ${inst.dependencias.map((d) => `${d.hijo} ← ${d.padre}`).join(", ")}.`;
}
