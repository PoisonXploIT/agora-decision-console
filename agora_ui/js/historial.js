/* AGORA UI - historial (fase 2: vista correspondiente) */

async function cargarHistorial(silencioso = false) {
  try {
    const d = await jsonFetch("/v1/runs?limit=200");
    HIST = d.runs || [];
    $("hist-count").textContent = `${d.count} runs`;
    renderHistorial();
  } catch (e) {
    if (!silencioso) $("hist-msg").textContent = "error: " + e.message;
  }
}

function renderHistorial() {
  const body = $("hist-body");
  if (!body) return;
  body.innerHTML = "";
  if (!HIST.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 6;
    td.className = "muted";
    td.textContent = "Sin decisiones todavia. Usa la pestana Decidir.";
    tr.appendChild(td);
    body.appendChild(tr);
    return;
  }
  for (const r of [...HIST].reverse()) {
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
  const ok = await confirmAction("Borrar decision", "Se elimina esta entrada del historial en memoria. No afecta a los modelos.");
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
