/* AGORA UI - decidir (fase 2: vista correspondiente) */

/* R-04: la línea del traductor en Decidir, en lenguaje llano: nombre del backend
   o del host, si está vivo y si es local o de nube. Sin URL completa ni "(auto)". */
function nombreDelTraductor(cfg) {
  if (cfg.backend) return cfg.backend;
  try {
    return new URL(cfg.base_url).hostname;
  } catch (e) {
    return "sin configurar";
  }
}

function pintarTraductor(cfg, vivo) {
  const info = $("ask-info");
  if (!info) return;
  const nombre = nombreDelTraductor(cfg);
  const sitio = (cfg.privacidad || "local") === "nube" ? "nube" : "local";
  info.textContent = `Traductor: ${nombre} · ${vivo ? "vivo" : "no accesible"} · ${sitio}`;
  const cambio = document.createElement("button");
  cambio.type = "button";
  cambio.className = "ghost";
  cambio.textContent = "Cambiar";
  cambio.addEventListener("click", () => {
    const tab = document.querySelector('button[data-vista="modelos"]');
    if (tab) tab.click();
  });
  info.appendChild(cambio);
}

/* ------------------------------------------------ modos de Decidir (A4-02) */

const MODOS = ["preguntar", "pack", "avanzado"];

function modoActual() {
  const activo = MODOS.find((m) => !document.getElementById("modo-" + m).hidden);
  return activo || "preguntar";
}

function initModos() {
  const tabs = MODOS.map((m) => document.getElementById("modo-tab-" + m));
  const mostrar = (modo) => {
    MODOS.forEach((m, i) => {
      const panel = document.getElementById("modo-" + m);
      if (!panel || !tabs[i]) return;
      panel.hidden = m !== modo;
      tabs[i].classList.toggle("active", m === modo);
      tabs[i].setAttribute("aria-checked", m === modo ? "true" : "false");
    });
    try { localStorage.setItem("agora-modo", modo); } catch (e) { /* navegacion bloqueada */ }
  };
  let guardado = "preguntar";
  try { guardado = localStorage.getItem("agora-modo") || "preguntar"; } catch (e) { /* sin acceso */ }
  if (!MODOS.includes(guardado)) guardado = "preguntar";
  mostrar(guardado);
  tabs.forEach((tab, i) => {
    if (!tab) return;
    tab.addEventListener("click", () => mostrar(MODOS[i]));
  });
  const grupo = document.querySelector('.segmentado[role="radiogroup"]');
  if (grupo) {
    grupo.addEventListener("keydown", (ev) => {
      if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
      const i = tabs.findIndex((t) => t.classList.contains("active"));
      if (i < 0) return;
      const siguiente = (i + (ev.key === "ArrowRight" ? 1 : -1) + MODOS.length) % MODOS.length;
      mostrar(MODOS[siguiente]);
      tabs[siguiente].focus();
    });
  }
}


async function cargarPacks() {
  const body = await jsonFetch("/v1/packs");
  PACKS = body.packs || [];
  const parte = $("parte").value;
  const packs = PACKS.filter((p) => p.part === parte);
  $("pack").innerHTML = packs
    .map((p) => `<option value="${esc(p.name)}">${esc(p.title || p.name)}</option>`)
    .join("");
  renderPreguntas(packActual());
}

function packActual() {
  const parte = $("parte").value;
  const packs = PACKS.filter((p) => p.part === parte);
  return packs.find((p) => p.name === $("pack").value) || packs[0];
}

function renderPreguntas(pack) {
  const cont = $("preguntas");
  if (!pack) {
    cont.innerHTML = '<p class="muted">(este pack no tiene preguntas)</p>';
    return;
  }
  cont.innerHTML = (pack.questions || [])
    .map(
      (q) => `
    <div class="pregunta">
      <p class="preg">${esc(q.prompt)}</p>
      <p class="meta"><span class="tipo">${esc(q.type)}</span>${q.criteria.map(esc).join(" - ")}</p>
    </div>`
    )
    .join("");
}

/* A4-08: Ctrl+Enter (o Cmd+Enter) lanza la acción primaria del modo visible. */
document.addEventListener("keydown", (ev) => {
  if (!(ev.ctrlKey || ev.metaKey) || ev.key !== "Enter") return;
  const campo = ev.target;
  if (!campo || campo.tagName !== "TEXTAREA") return;
  const vista = document.getElementById("vista-decidir");
  if (!vista || !vista.contains(campo)) return;
  ev.preventDefault();
  const modo = modoActual();
  if (modo === "preguntar") preguntar();
  else if (modo === "pack") decidir();
  else if (document.getElementById("usar-manual").checked) decidir();
  else generarPregunta();
});

/* ---------------------------------------------------- pregunta desde texto */

async function generarPregunta() {
  const texto = $("nl").value.trim();
  if (!texto) {
    $("manual").value = "escribe una instrucción arriba";
    return;
  }
  $("manual").value = "generando con el modelo local...";
  try {
    const d = await jsonFetch("/v1/questions/from-text", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: texto }),
    });
    const q = d.question || {};
    if (!["choice", "score", "noul"].includes(q.type) || !Array.isArray(q.criteria) || !q.criteria.length) {
      throw new Error("el LLM no devolvió una pregunta válida (type/criteria)");
    }
    $("manual").value = JSON.stringify(q, null, 2);
    $("usar-manual").checked = true;
    if (d.generado_por) {
      $("gen-info").textContent =
        `Generado por ${d.generado_por.model} en ${d.generado_por.url} ` +
        `(${d.generado_por.tipo}). Los modelos de decisión (LAYA / JEV) no hacen esto: ` +
        `solo clasifican sobre las opciones ya dadas.`;
    }
  } catch (e) {
    $("manual").value = "error: " + e.message;
    $("gen-info").textContent =
      "No se pudo generar. Ese paso lo hace el LLM de chat, que se configura en la pestaña " +
      "Modelos (LLM traductor). Si está apagado, levanta tu servidor local (llama.cpp :8080, " +
      "Ollama :11434, Strata :8080) y pulsa Detectar en la pestaña Modelos. Los modelos de decisión " +
      "(LAYA / JEV) no pueden compilar la pregunta: solo clasifican sobre las opciones " +
      "ya dadas. Puedes escribir el JSON a mano o usar un pack.";
  }
}

/* ------------------------------------------- LLM traductor (chat) y preguntar */

/* T-04: si el traductor no está, el usuario ve qué hacer, no un 502 técnico. */
function sinTraductor(e) {
  const m = String((e && e.message) || "");
  return m.includes("502") || /traductor/i.test(m);
}

function bloqueSinTraductor(contenedor) {
  const el = $(contenedor);
  if (!el) return;  // sin destino, no hay aviso que pintar
  el.textContent = "";
  const boton = document.createElement("button");
  boton.type = "button";
  boton.className = "ghost";
  boton.textContent = "Ir a Modelos";
  boton.addEventListener("click", () => irAModelos());
  if (el.tagName === "DIV") {
    const parrafo = document.createElement("p");
    parrafo.className = "err";
    parrafo.textContent = "No hay traductor disponible. Elige uno en Modelos.";
    parrafo.appendChild(boton);
    el.appendChild(parrafo);
  } else {
    el.textContent = "No hay traductor disponible. Elige uno en Modelos.";
    el.appendChild(boton);
  }
}

function irAModelos() {
  const tab = document.querySelector('.tab[data-vista="modelos"]');
  if (tab) tab.click();
}

async function generarEstado() {
  const texto = $("estado-nl").value.trim();
  if (!texto) { $("estado-msg").textContent = "describe primero el caso"; return; }
  $("estado-msg").textContent = "generando estado...";
  try {
    const d = await jsonFetch("/v1/state/from-text", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: texto }),
    });
    const json = JSON.stringify(d.state, null, 2);
    $("estado").value = json;
    $("estado-msg").textContent = `${Object.keys(d.state).length} claves en el estado`;
    aviso("Estado generado desde la descripción", "ok");
  } catch (e) {
    if (sinTraductor(e)) bloqueSinTraductor("estado-msg");
    else $("estado-msg").textContent = "error: " + e.message;
  }
}

function copiarEstado() {
  const texto = $("estado-nl").value.trim();
  if (!texto) { $("estado-msg").textContent = "describe primero el caso"; return; }
  $("estado-msg").textContent = "generando...";
  jsonFetch("/v1/state/from-text", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: texto }),
  }).then((d) => {
    const json = JSON.stringify(d.state, null, 2);
    $("estado").value = json;
    navigator.clipboard && navigator.clipboard.writeText(json);
    $("estado-msg").textContent = "";
    aviso("Copiado al cuadro Estado y al portapapeles", "ok");
  }).catch((e) => {
    if (sinTraductor(e)) bloqueSinTraductor("estado-msg");
    else $("estado-msg").textContent = "error: " + e.message;
  });
}

function tarjetaAsk(data) {
  const q = data.question || {};
  const d = data.decision || null;
  const route = data.routing || {};
  const quien = `<span class="badge local">${esc(route.backend || "?")}</span>`;
  const motivo = esc(route.motivo || "") + (route.fuente ? ` [${esc(route.fuente)}]` : "");
  const prob = d && d.probabilities ? Object.entries(d.probabilities)
    .map(([k, v]) => `<div class="fila-prob${v === Math.max(...Object.values(d.probabilities)) ? " gana" : ""}">` +
      `<span class="nombre">${esc(k)}</span><span class="barra"><span class="barra-fill" data-ancho="${Math.round(v * 100)}"></span></span>` +
      `<span class="valor">${v.toFixed(3)}</span></div>`).join("") : "";
  const extra = [];
  if (d && d.expected != null) extra.push(`esperado <b>${d.expected.toFixed(3)}</b>`);
  if (d && d.action) extra.push(`acción <b>${esc(d.action)}</b>`);
  return `
  <div class="tarjeta">
    <h3>${esc(q.id || "pregunta")} <span class="muted">${esc(q.type || "")}</span></h3>
    <p class="preg">${esc(q.prompt || "")}</p>
    <p class="meta muted">criterios: ${(q.criteria || []).map(esc).join(" - ")}</p>
    ${d ? bandas(d) : ""}
    ${d ? veredicto(d) : ""}
    ${prob}
    ${extra.length ? `<p class="extra">${extra.join(" &nbsp; ")}</p>` : ""}
    <p class="meta muted">responde ${quien} - ${motivo}</p>
    ${data.aviso ? `<p class="err">${esc(data.aviso)}</p>` : ""}
  </div>`;
}

async function preguntar() {
  const texto = $("nl").value.trim();
  if (!texto) { $("ask-info").textContent = "escribe una pregunta arriba"; return; }
  let estado;
  try { estado = JSON.parse($("estado").value || "{}"); }
  catch (e) { $("tarjetas").innerHTML = `<p class="err">estado no es JSON: ${esc(e.message)}</p>`; return; }
  const boton = $("ask");
  boton.disabled = true;
  boton.textContent = "Preguntando...";
  $("salida-estado").setAttribute("aria-busy", "true");
  $("tarjetas").innerHTML = '<p class="vacio">Compilando la pregunta tipada...</p>';
  $("salida-estado").textContent = "preguntando";
  try {
    const d = await jsonFetch("/v1/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text: texto,
        state: estado,
        mode: $("ask-todos").checked ? "all" : "auto",
      }),
    });
    $("manual").value = JSON.stringify(d.question, null, 2);
    $("usar-manual").checked = true;
    if (d.decision) {
      $("tarjetas").innerHTML = tarjetaAsk(d);
      aplicarAnchos($("tarjetas"));
      $("traza").textContent = JSON.stringify(d.decision.trace, null, 2);
    } else {
      const cols = (d.decisions || []).map((dec) => compColumna(dec.trace.backend, dec, null)).join("");
      $("tarjetas").innerHTML = `<div class="cmp"><h3>${esc(d.question.id)} <span class="muted">${esc(d.question.prompt)}</span></h3>` +
        `<div class="cols">${cols}</div>` +
        `<p class="acuerdo">acuerdo: <span class="${d.acuerdo_argmax ? "si" : "no"}">${d.acuerdo_argmax ? "sí (" + esc(d.acuerdo_argmax) + ")" : "no"}</span></p>` +
        Object.entries(d.avisos || {}).filter(([, v]) => v)
          .map(([k, v]) => `<p class="err">${esc(k)}: ${esc(v)}</p>`).join("");
      aplicarAnchos($("tarjetas"));
      $("traza").textContent = JSON.stringify(d.routing, null, 2);
    }
    const cb = d.compiled_by || {};
    pintarTraductor({ backend: cb.backend, base_url: cb.url, privacidad: cb.privacidad }, cb.vivo);
    $("ask-info").textContent += " — el modelo de decisión no inventa la pregunta: solo responde sobre los criterios dados.";
    $("salida-estado").textContent = "listo";
  } catch (e) {
    if (sinTraductor(e)) {
      $("tarjetas").innerHTML = "";
      bloqueSinTraductor("tarjetas");
      /* La linea del traductor no puede decir "vivo" mientras falla: se refresca. */
      cargarChatConfig().catch(() => {});
    } else {
      $("tarjetas").innerHTML = `<p class="err">error: ${esc(e.message)}</p>`;
    }
    $("salida-estado").textContent = "error";
    $("salida-estado").className = "err";
  } finally {
    boton.disabled = false;
    boton.textContent = "Preguntar";
    $("salida-estado").removeAttribute("aria-busy");
    const titular = document.querySelector("#tarjetas .veredicto-titulo");
    if (titular) {
      titular.setAttribute("tabindex", "-1");
      titular.focus();
    }
  }
}

/* ------------------------------------------------------------ render */

/* A4-04: bandas de aviso dentro de la tarjeta. */
function bandas(decision) {
  const probs = Object.values(decision.probabilities || {});
  const out = [];
  if (decision.trace && decision.trace.backend === "mock") {
    out.push('<div class="banda-demo">Resultado de prueba: no lo genera ningún modelo</div>');
  }
  if (probs.length > 1) {
    const dif = Math.max(...probs) - Math.min(...probs);
    if (dif < 0.10) {
      out.push('<div class="banda-aviso">Distribución casi plana: el modelo no tiene datos para decidir; revisa el estado</div>');
    }
  }
  return out.join("");
}

function veredicto(decision) {
  const probs = decision.probabilities || {};
  const orden = Object.entries(probs).sort((a, b) => b[1] - a[1]);
  if (!orden.length) return "";
  const dif = orden[0][1] - (orden.length > 1 ? orden[1][1] : 0);
  const conf = dif >= 0.30 ? "clara" : dif < 0.15 ? "ajustada" : "media";
  let titular;
  if (decision.type === "score") {
    titular = decision.expected != null
      ? `Esperado ${decision.expected.toFixed(2)} de ${orden.length}`
      : "Valor esperado no informado";
  } else if (decision.type === "noul") {
    titular = decision.action || orden[0][0];
  } else {
    titular = orden[0][0];
  }
  return `<div class="veredicto confianza-${esc(conf)}">
    <span class="veredicto-titulo">${esc(titular)}</span>
    <span class="veredicto-valor">${Math.round(orden[0][1] * 100)} %</span>
    <span class="confianza">confianza ${esc(conf)}</span>
  </div>`;
}

function tarjeta(decision, pregunta) {
  const probs = decision.probabilities || {};
  const max = Math.max(...Object.values(probs), 0);
  const filas = Object.entries(probs)
    .map(([k, v]) => {
      const pct = Math.round(v * 100);
      const gana = v === max ? " gana" : "";
      return `
      <div class="fila-prob${gana}">
        <span class="nombre">${esc(k)}</span>
        <span class="barra"><span class="barra-fill" data-ancho="${pct}"></span></span>
        <span class="valor">${v.toFixed(3)}</span>
      </div>`;
    })
    .join("");
  const extra = [];
  if (decision.expected != null) extra.push(`esperado <b>${decision.expected.toFixed(3)}</b>`);
  if (decision.action != null) extra.push(`acción <b>${esc(decision.action)}</b>`);
  return `
  <div class="tarjeta">
    <h3>${esc(decision.question_id)}</h3>
    <p class="preg">${esc(pregunta ? pregunta.prompt : "")}</p>
    ${bandas(decision)}
    ${veredicto(decision)}
    ${filas}
    ${extra.length ? `<p class="extra">${extra.join(" &nbsp; ")}</p>` : ""}
  </div>`;
}

function compColumna(nombre, decision, error) {
  const etiqueta = decision && decision.trace
    ? (decision.trace.backend === "mock"
        ? ' <span class="etiqueta etiqueta-demo">demo</span>'
        : decision.trace.privacy === "cloud"
          ? ' <span class="etiqueta etiqueta-nube">nube</span>'
          : '')
    : '';
  if (error) {
    return `<div class="col"><h4>${esc(nombre)}${etiqueta}</h4><p class="err">${esc(error)}</p></div>`;
  }
  const probs = decision.probabilities || {};
  const max = Math.max(...Object.values(probs), 0);
  const filas = Object.entries(probs)
    .map(([k, v]) => {
      const pct = Math.round(v * 100);
      const gana = v === max ? " gana" : "";
      return `
      <div class="fila-prob${gana}">
        <span class="nombre">${esc(k)}</span>
        <span class="barra"><span class="barra-fill" data-ancho="${pct}"></span></span>
        <span class="valor">${v.toFixed(3)}</span>
      </div>`;
    })
    .join("");
  const ms = decision.trace && decision.trace.latency_ms != null ? Math.round(decision.trace.latency_ms) + " ms" : "";
  return `<div class="col"><h4>${esc(nombre)}${etiqueta}</h4>${filas}<p class="meta muted">${ms}</p></div>`;
}

/* A4-09: resumen del acuerdo encima de las columnas. */
function comparacion(pregunta, entradas) {
  const validas = entradas.filter((e) => e.decision);
  const ganadores = validas.map((e) => argmaxDe(e.decision.probabilities));
  const recuento = {};
  ganadores.forEach((g) => { recuento[g] = (recuento[g] || 0) + 1; });
  let resumen;
  if (!ganadores.length) {
    resumen = "Ningún backend respondió";
  } else if (new Set(ganadores).size === 1) {
    resumen = `Coinciden ${ganadores.length} de ${entradas.length} backends: ${ganadores[0]}`;
  } else {
    resumen = "Sin acuerdo: " +
      Object.entries(recuento).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${k} ${v}`).join(", ");
  }
  return `
  <div class="cmp">
    <h3>${esc(pregunta.id)} <span class="muted">${esc(pregunta.prompt)}</span></h3>
    <p class="acuerdo">${esc(resumen)}</p>
    <div class="cols">${entradas.map((e) => compColumna(e.nombre, e.decision, e.error)).join("")}</div>
  </div>`;
}

function preguntasActivas() {
  if ($("usar-manual").checked) {
    const q = JSON.parse($("manual").value);
    return [q];
  }
  const pack = packActual();
  return pack ? pack.questions || [] : [];
}

async function decidir() {
  const salida = $("salida-estado");
  const boton = $("decidir");
  salida.textContent = "";
  /* A4-07: el boton primario se deshabilita mientras se decide */
  boton.disabled = true;
  boton.textContent = "Decidiendo...";
  salida.setAttribute("aria-busy", "true");
  let estado;
  try {
    estado = JSON.parse($("estado").value || "{}");
  } catch (e) {
    $("traza").textContent = "estado no es JSON válido: " + e.message;
    salida.textContent = "estado inválido";
    salida.className = "err";
    return;
  }
  let preguntas;
  try {
    preguntas = preguntasActivas();
  } catch (e) {
    $("tarjetas").innerHTML = `<p class="err">pregunta manual no es JSON válido: ${esc(e.message)}</p>`;
    return;
  }
  if (!preguntas.length) {
    $("tarjetas").innerHTML = '<p class="vacio">sin preguntas que decidir</p>';
    return;
  }

  const comparar = $("comparar").checked;
  const backend = $("backend").value;
  $("tarjetas").innerHTML = '<p class="vacio">Pensando...</p>';
  salida.textContent = comparar ? "comparando backends" : "consultando " + backend;
  salida.className = "muted";

  try {
    const bloques = [];
    const filasMatriz = [];
    let ultimaTraza = null;
    ABORTAR_CMP = false;
    $("cancelar-cmp").classList.toggle("hidden", !comparar);
    for (const q of preguntas) {
      if (comparar) {
        const entradas = [];
        const candidatos = BACKENDS.filter((b) => b.kind !== "chat");
        let i = 0;
        for (const b of candidatos) {
          if (ABORTAR_CMP) break;
          i += 1;
          salida.textContent = `comparando ${i}/${candidatos.length}: ${b.name}`;
          try {
            const ctrl = new AbortController();
            const timer = setTimeout(() => ctrl.abort(), 15000);
            const d = await jsonFetch("/v1/decide", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              signal: ctrl.signal,
              body: JSON.stringify({ question: q, state: estado, backend: b.name }),
            });
            clearTimeout(timer);
            entradas.push({ nombre: b.name, decision: d });
            ultimaTraza = d.trace;
          } catch (e) {
            const msg = e.name === "AbortError" ? "timeout 15 s" : String(e.message || e);
            entradas.push({ nombre: b.name, error: msg });
          }
        }
        if (ABORTAR_CMP) {
          bloques.push(`<p class="err">comparación cancelada (${entradas.length}/${candidatos.length} backends)</p>`);
          break;
        }
        filasMatriz.push({ q, entradas });
        bloques.push(comparacion(q, entradas));
      } else {
        const d = await jsonFetch("/v1/decide", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question: q, state: estado, backend }),
        });
        bloques.push(tarjeta(d, q));
        ultimaTraza = d.trace;
      }
    }
    $("tarjetas").innerHTML = bloques.join("") + (comparar ? tablaMatriz(filasMatriz) : "");
    aplicarAnchos($("tarjetas"));
    $("traza").textContent = JSON.stringify(ultimaTraza, null, 2);
    salida.textContent = ABORTAR_CMP ? "comparación cancelada" : "listo";
  } catch (e) {
    $("tarjetas").innerHTML = `<p class="err">error: ${esc(e.message || e)}</p>`;
    salida.textContent = "error";
    salida.className = "err";
  } finally {
    boton.disabled = false;
    boton.textContent = "Decidir";
    salida.removeAttribute("aria-busy");
    const titular = document.querySelector("#tarjetas .veredicto-titulo");
    if (titular) {
      titular.setAttribute("tabindex", "-1");
      titular.focus();
    }
  }
}

/* ------------------------------------------------------------ informe pdf */
