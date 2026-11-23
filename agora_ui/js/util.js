/* AGORA UI - util (fase 2: vista correspondiente) */

/* Tema (A3-09b): la aplicacion esta en js/tema.js, cargado en el head. Aqui queda
   el listener, porque el boton del header no existia cuando corre el head. */
const botonTema = document.getElementById("chip-tema");
if (botonTema) {
  botonTema.addEventListener("click", () => aplicarTema(TEMAS[(TEMAS.indexOf(temaGuardado()) + 1) % TEMAS.length]));
}

/* A6-02: avisos efimeros (toasts) accesibles. El contenedor lleva role="status"
   para que un lector de pantalla anuncie cada aviso. */
const contenedorAvisos = document.createElement("div");
contenedorAvisos.id = "avisos";
contenedorAvisos.setAttribute("role", "status");
contenedorAvisos.setAttribute("aria-live", "polite");
document.body.appendChild(contenedorAvisos);

function aviso(texto, tipo) {  
  const el = document.createElement("p");
  el.className = "aviso aviso-" + (tipo || "ok");
  el.textContent = texto;
  contenedorAvisos.appendChild(el);
  setTimeout(() => {
    el.classList.add("aviso-cerrando");
    setTimeout(() => el.remove(), 400);
  }, 4000);
}

function esc(s) {
  const d = document.createElement("div");
  d.textContent = String(s);
  return d.innerHTML;
}

/* Las barras se ajustan por CSSOM (data-ancho): la CSP prohíbe el estilo inline */

function chip(id, texto, estado) {
  const el = $(id);
  if (!el) return;
  el.textContent = texto;
  el.classList.remove("ok", "err");
  if (estado) el.classList.add(estado);
}

/* ---------------------------------------------------------------- carga */

function confirmAction(title, text) {
  return new Promise((resolve) => {
    const dlg = $("confirm");
    $("confirm-title").textContent = title;
    $("confirm-text").textContent = text;
    const buttons = [...dlg.querySelectorAll("button[value]")];
    const finish = (value) => {
      buttons.forEach((b) => b.removeEventListener("click", b._onClick));
      dlg.removeEventListener("cancel", onCancel);
      dlg.close();
      resolve(value === "ok");
    };
    const onCancel = (ev) => { ev.preventDefault(); finish("cancel"); };
    buttons.forEach((b) => {
      b._onClick = (ev) => { ev.preventDefault(); finish(b.value); };
      b.addEventListener("click", b._onClick);
    });
    dlg.addEventListener("cancel", onCancel);
    dlg.showModal();
  });
}

function slug(txt) {
  return String(txt || "informe").toLowerCase()
    .normalize("NFD").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40) || "informe";
}

function horaCorta(ts) {
  if (!ts) return "—";
  return new Date(ts * 1000).toLocaleTimeString("es-ES");
}

function argmaxDe(probs) {
  let best = null, bp = -1;
  for (const [k, v] of Object.entries(probs)) if (v > bp) { bp = v; best = k; }
  return best;
}

/* ------------------------------------------------------------ decidir */

function argmaxProbs(probs) {
  let best = "—", bp = -1;
  for (const [k, v] of Object.entries(probs || {})) {
    if (v > bp) { bp = v; best = k; }
  }
  return best;
}

function filaTabla(celdas) {
  const tr = document.createElement("tr");
  for (const c of celdas) {
    const td = document.createElement("td");
    td.textContent = c;
    tr.appendChild(td);
  }
  return tr;
}

function descargarJson(run) {
  const blob = new Blob([JSON.stringify(run, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `agora-run-${run.id}.json`;
  a.click();
  URL.revokeObjectURL(a.href);
}

function aplicarAnchos(root) {
  if (!root) return;
  root.querySelectorAll(".barra-fill").forEach((el) => {
    el.style.width = (Number(el.dataset.ancho) || 0) + "%";
  });
}
