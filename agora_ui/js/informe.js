/* AGORA UI - informe (fase 2: vista correspondiente) */

/* El informe PDF es binario: no pasa por jsonFetch. Gestiona el 428 de nube (C-05). */
async function fetchInforme(body) {
  const cabecera = { "Content-Type": "application/json" };
  if (sessionStorage.getItem("agora-nube-ok") === "1") {
    cabecera["X-AGORA-Cloud-OK"] = "1";
  }
  const r = await fetch(API + "/v1/report", {
    method: "POST", headers: cabecera, body: JSON.stringify(body),
  });
  if (r.status !== 428) return r;
  let detail = "";
  try {
    const j = await r.json();
    detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail ?? j);
  } catch (e) { /* texto plano */ }
  const ok = await confirmAction("El informe incluiría un backend de nube", detail + ". ¿Continuar?");
  if (!ok) return null;
  sessionStorage.setItem("agora-nube-ok", "1");
  return fetch(API + "/v1/report", {
    method: "POST",
    headers: { ...cabecera, "X-AGORA-Cloud-OK": "1" },
    body: JSON.stringify(body),
  });
}


async function informePdf() {
  const salida = $("salida-estado");
  let estado;
  try {
    estado = JSON.parse($("estado").value || "{}");
  } catch (e) {
    salida.textContent = "estado no es JSON válido";
    salida.className = "err";
    return;
  }
  const nombres = BACKENDS.map((b) => b.name);
  let body;
  if ($("usar-manual").checked) {
    let q;
    try {
      q = JSON.parse($("manual").value);
    } catch (e) {
      salida.textContent = "pregunta manual no es JSON válido";
      salida.className = "err";
      return;
    }
    body = { title: "Informe de decisión", state: estado, questions: [q], backends: nombres };
  } else {
    const pack = packActual();
    if (!pack) {
      salida.textContent = "sin pack seleccionado";
      return;
    }
    body = {
      title: "Informe: " + (pack.title || pack.name),
      state: estado,
      pack: pack.name,
      backends: nombres,
    };
  }
  salida.textContent = "generando informe...";
  salida.className = "muted";
  try {
    const r = await fetchInforme(body);
    if (!r) {
      salida.textContent = "Informe cancelado: incluye un backend de nube";
      salida.className = "err";
      return;
    }
    if (!r.ok) throw new Error(await r.text());
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "agora-informe.pdf";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    salida.textContent = "informe descargado";
  } catch (e) {
    salida.textContent = "error: " + e.message;
    salida.className = "err";
  }
}

function tablaMatriz(filas) {
  if (!filas.length) return "";
  const cols = BACKENDS.filter((b) => b.kind !== "chat").map((b) => b.name);
  let html = '<div class="tabla-wrap"><table class="tabla"><caption class="sr-only">Matriz pregunta por backend</caption>' +
    '<thead><tr><th scope="col">Pregunta</th>' +
    cols.map((c) => `<th scope="col">${esc(c)}</th>`).join("") +
    "</tr></thead><tbody>";
  for (const f of filas) {
    html += `<tr><td class="preg">${esc(f.q.id || "")}</td>`;
    for (const c of cols) {
      const e = f.entradas.find((x) => x.nombre === c);
      const txt = !e ? "—" : e.error ? "error" : argmaxProbs(e.decision.probabilities);
      html += `<td>${esc(txt)}</td>`;
    }
    html += "</tr>";
  }
  return html + "</tbody></table></div>";
}

/* ------------------------------------------------- pestanas y sondeo */

async function abrirInforme() {
  const dlg = $("report-dialog");
  $("rep-pack").innerHTML = PACKS.map((p) => `<option value="${esc(p.name)}">${esc(p.title || p.name)}</option>`).join("");
  const actual = packActual();
  if (actual) $("rep-pack").value = actual.name;
  $("rep-backends").innerHTML = BACKENDS.map((b) =>
    `<label><input type="checkbox" value="${esc(b.name)}" checked> ${esc(b.name)}</label>`).join("");
  $("rep-preview").textContent = "Calculando resumen...";
  dlg.showModal();
  await previsualizarInforme();
}

function seleccionInforme() {
  const pack = $("rep-pack").value;
  const backends = [...$("rep-backends").querySelectorAll("input:checked")].map((i) => i.value);
  return { pack, backends };
}

async function previsualizarInforme() {
  const { pack, backends } = seleccionInforme();
  const body = { pack, backends };
  try {
    const d = await jsonFetch("/v1/report/preview", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    const primeras = d.questions.slice(0, 3).map((q) => q.id).join(", ");
    $("rep-preview").textContent =
      `${d.question_count} preguntas x ${d.backend_count} backends` +
      (primeras ? ` (${primeras}${d.question_count > 3 ? ", ..." : ""})` : "") +
      (backends.length ? "" : " - sin backends seleccionados");
  } catch (e) {
    $("rep-preview").textContent = "error: " + e.message;
  }
}

async function descargarInforme() {
  const { pack, backends } = seleccionInforme();
  if (!backends.length) {
    $("rep-preview").textContent = "selecciona al menos un backend";
    return;
  }
  const body = { pack, backends, title: "Informe: " + pack };
  $("rep-preview").textContent = "generando PDF...";
  try {
    const r = await fetchInforme(body);
    if (!r) {
      $("rep-preview").textContent = "Informe cancelado: incluye un backend de nube";
      return;
    }
    if (!r.ok) throw new Error(await r.text());
    const blob = await r.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `agora-${slug(pack)}.pdf`;
    a.click();
    URL.revokeObjectURL(a.href);
    $("rep-preview").textContent = "descargado";
  } catch (e) {
    $("rep-preview").textContent = "error: " + e.message;
  }
}
