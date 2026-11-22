/* AGORA UI - api (fase 2: vista correspondiente) */

async function jsonFetch(url, opts) {
  opts = opts || {};
  const rutasDeNube = ["/v1/decide", "/v1/ask", "/v1/report", "/v1/runs/",
                       "/v1/questions/from-text", "/v1/state/from-text"];
  if (rutasDeNube.some((p) => url.startsWith(p)) && sessionStorage.getItem("agora-nube-ok") === "1") {
    opts.headers = { ...(opts.headers || {}), "X-AGORA-Cloud-OK": "1" };
  }
  const r = await fetch(API + url, opts);
  if (r.status === 428) {
    let detail = "";
    try {
      const j = await r.json();
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail ?? j);
    } catch (e) { /* texto plano */ }
    if (detail.includes("nube")) {
      const ok = await confirmAction("El estado se enviara a la nube", detail + ". ¿Continuar?");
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
