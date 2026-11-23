/* AGORA UI - api (fase 2: vista correspondiente) */

/* A6-08: si el servidor se reinicia, el token de sesion cambia y todo da 401.
   Se avisa una sola vez, con una banda fija, y se para el sondeo hasta recargar. */
let sesionCaducada = false;

function avisarSesionCaducada() {
  if (sesionCaducada) return;
  sesionCaducada = true;
  if (typeof detenerSondeo === "function") detenerSondeo();
  const banda = document.createElement("div");
  banda.id = "banda-sesion";
  banda.className = "banda-aviso";
  banda.setAttribute("role", "alert");
  banda.textContent = "La sesión ha caducado (el servidor se ha reiniciado). Recarga la página. ";
  const boton = document.createElement("button");
  boton.type = "button";
  boton.className = "ghost";
  boton.textContent = "Recargar";
  boton.addEventListener("click", () => window.location.reload());
  banda.appendChild(boton);
  document.body.prepend(banda);
}


async function jsonFetch(url, opts) {
  opts = opts || {};
  /* A6-08: caducada la sesion, no se hace ninguna peticion mas hasta recargar. */
  if (sesionCaducada) throw new Error("sesión caducada: recarga la página");
  const rutasDeNube = ["/v1/decide", "/v1/ask", "/v1/report", "/v1/runs/",
                       "/v1/questions/from-text", "/v1/state/from-text"];
  if (rutasDeNube.some((p) => url.startsWith(p)) && sessionStorage.getItem("agora-nube-ok") === "1") {
    opts.headers = { ...(opts.headers || {}), "X-AGORA-Cloud-OK": "1" };
  }
  const r = await fetch(API + url, opts);
  if (r.status === 401) {
    avisarSesionCaducada();
    throw new Error("401 sesión caducada");
  }
  if (r.status === 428) {
    let detail = "";
    try {
      const j = await r.json();
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail ?? j);
    } catch (e) { /* texto plano */ }
    if (detail.includes("nube")) {
      const ok = await confirmAction("El estado se enviará a la nube", detail + ". ¿Continuar?");
      if (ok) {
        sessionStorage.setItem("agora-nube-ok", "1");
        return jsonFetch(url, {
          ...opts,
          headers: { ...(opts.headers || {}), "X-AGORA-Cloud-OK": "1" },
        });
      }
    }
    throw new Error(`${r.status} ${detail}`);
  }
  if (!r.ok) {
    let detail = await r.text();
    try {
      const j = JSON.parse(detail);
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail ?? j);
    } catch (e) { /* texto plano */ }
    throw new Error(`${r.status} ${detail}`);
  }
  return r.json();
}

/* Dialogo de confirmacion (botones + Escape; sin depender del evento close). */
