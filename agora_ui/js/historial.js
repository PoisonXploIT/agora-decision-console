/* AGORA UI - historial (fase 2: vista correspondiente) */

/* A5-04: filtro por backend, busqueda en cliente y paginas de 50 */
const PAGINA = 50;
let H_OFFSET = 0;
let H_TOTAL = 0;

async function cargarHistorial(silencioso = false) {
  const params = new URLSearchParams({ limit: String(PAGINA), offset: String(H_OFFSET) });
  const sel = document.getElementById("hist-backend");
  /* la lista de backends se rellena aqui: el codigo de nivel de fichero no puede
     llamar a jsonFetch porque la constante API se define en app.js, que carga al final */
  if (sel && sel.options.length <= 1) await rellenarFiltroBackends();
  if (sel && sel.value) params.set("backend", sel.value);
  try {
    const d = await jsonFetch("/v1/runs?" + params.toString());
    HIST = d.runs || [];
    H_TOTAL = d.count || 0;
    $("hist-count").textContent = `${H_TOTAL} runs`;
    renderHistorial();
  } catch (e) {
    if (!silencioso) $("hist-msg").textContent = "error: " + e.message;
  }
}

async function rellenarFiltroBackends() {
  const sel = document.getElementById("hist-backend");
  if (!sel) return;
  try {
    const b = await jsonFetch("/backends");
    sel.innerHTML = '<option value="">Todos</option>' +
      (b.backends || []).map((x) => `<option value="${esc(x.name)}">${esc(x.name)}</option>`).join("");
  } catch (e) {
    sel.innerHTML = '<option value="">Todos</option>';
  }
}

function runsFiltrados() {
  const q = (document.getElementById("hist-busca").value || "").trim().toLowerCase();
  if (!q) return HIST;
  return HIST.filter((r) => {
    const preg = ((r.question && r.question.prompt) || r.question_id || "").toLowerCase();
    const verd = String(argmaxProbs(r.probabilities) || "").toLowerCase();
    return preg.includes(q) || verd.includes(q);
  });
}

function estadoVacio(body, total) {
  const tr = document.createElement("tr");
  const td = document.createElement("td");
  td.colSpan = 6;
  td.className = "muted";
  if (total === 0) {
    td.textContent = "Todavía no hay decisiones. Ve a Decidir para lanzar la primera.";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "ghost";
    btn.textContent = "Ir a Decidir";
    btn.addEventListener("click", () => document.querySelector('.tab[data-vista="decidir"]').click());
    td.appendChild(btn);
  } else {
    td.textContent = "Ningún resultado con este filtro."
  }
  tr.appendChild(td);
  body.appendChild(tr);
}

function renderHistorial() {
  const body = $("hist-body");
  if (!body) return;
  const runs = runsFiltrados();
  const pagina = Math.floor(H_OFFSET / PAGINA) + 1;
  const paginas = Math.max(1, Math.ceil(H_TOTAL / PAGINA));
  $("hist-page").textContent = `pagina ${pagina} de ${paginas}`;
  $("hist-prev").disabled = H_OFFSET === 0;
  $("hist-next").disabled = H_OFFSET + PAGINA >= H_TOTAL;
  body.innerHTML = "";
  if (!runs.length) {
    estadoVacio(body, H_TOTAL);
    return;
  }
  for (const r of [...runs].reverse()) {
    const tr = document.createElement("tr");
    const add = (txt, cls) => {
      const td = document.createElement("td");
      if (cls) td.className = cls;
      td.textContent = txt;
      tr.appendChild(td);
      return td;
    };
    add(horaCorta(r.ts));
    add((r.question && (r.question.prompt || r.question_id)) || r.question_id || "—", "preg");
    add(r.backend || "—");
    add(argmaxProbs(r.probabilities));
    add(Math.round(r.latency_ms || 0) + " ms", "num");
    const td = document.createElement("td");
    td.className = "acciones-celda";
    const bReplay = document.createElement("button");
    bReplay.type = "button";
    bReplay.className = "ghost";
    bReplay.textContent = "Repetir";
    bReplay.addEventListener("click", () => replayRun(r.id));
    const bJson = document.createElement("button");
    bJson.type = "button";
    bJson.className = "ghost";
    bJson.textContent = "JSON";
    bJson.addEventListener("click", () => descargarJson(r));
    const bDel = document.createElement("button");
    bDel.type = "button";
    bDel.className = "quitar";
    bDel.textContent = "Borrar";
    bDel.addEventListener("click", () => borrarRun(r.id));
    td.append(bReplay, bJson, bDel);
    tr.appendChild(td);
    body.appendChild(tr);
  }
}

async function replayRun(id) {
  $("hist-msg").textContent = "repitiendo...";
  try {
    const d = await jsonFetch(`/v1/runs/${encodeURIComponent(id)}/replay`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
    });
    $("hist-msg").textContent = `repetido: ${argmaxProbs(d.probabilities)} (${Math.round(d.trace.latency_ms || 0)} ms)`;
    await cargarHistorial(true);
  } catch (e) {
    $("hist-msg").textContent = "error: " + e.message;
  }
}

async function borrarRun(id) {
  const ok = await confirmAction("Borrar decisión", "Se elimina esta entrada del historial en memoria. No afecta a los modelos.");
  if (!ok) return;
  try {
    await jsonFetch(`/v1/runs/${encodeURIComponent(id)}`, { method: "DELETE" });
    await cargarHistorial(true);
  } catch (e) {
    $("hist-msg").textContent = "error: " + e.message;
  }
}

function exportarCsv() {
  const filas = [["hora", "pregunta", "backend", "veredicto", "latencia_ms"]];
  for (const r of HIST) {
    filas.push([
      new Date((r.ts || 0) * 1000).toISOString(),
      (r.question && r.question.prompt) || r.question_id || "",
      r.backend || "",
      argmaxProbs(r.probabilities),
      String(Math.round(r.latency_ms || 0)),
    ]);
  }
  const csv = filas.map((f) => f.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(",")).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  a.download = "agora-historial.csv";
  a.click();
  URL.revokeObjectURL(a.href);
}

document.getElementById("hist-backend").addEventListener("change", () => { H_OFFSET = 0; cargarHistorial(); });
document.getElementById("hist-busca").addEventListener("input", () => renderHistorial());
document.getElementById("hist-prev").addEventListener("click", () => {
  H_OFFSET = Math.max(0, H_OFFSET - PAGINA);
  cargarHistorial(true);
});
document.getElementById("hist-next").addEventListener("click", () => {
  H_OFFSET = H_OFFSET + PAGINA;
  cargarHistorial(true);
});
rellenarFiltroBackends();

async function vaciarHistorial() {
  const ok = await confirmAction("Vaciar historial", "Se borran todas las decisiones guardadas en memoria. No se puede deshacer.");
  if (!ok) return;
  try {
    const d = await jsonFetch("/v1/runs", { method: "DELETE" });
    $("hist-msg").textContent = `${d.cleared} entradas borradas`;
    await cargarHistorial(true);
  } catch (e) {
    $("hist-msg").textContent = "error: " + e.message;
  }
}
