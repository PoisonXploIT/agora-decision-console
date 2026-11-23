/* AGORA UI - modelos (fase 2: vista correspondiente) */

/* B-14: un mismo orden para el desplegable de Decidir y para el de Roles.
   Cualquier modelo puede ser decisor; el demo es el ultimo (D3). */
function ordenBackends(bds) {
  const esDemo = (b) => b.name === "mock";
  const locales = bds.filter((b) => !esDemo(b) && b.privacy === "local");
  const nubes = bds.filter((b) => !esDemo(b) && b.privacy === "cloud");
  const demo = bds.filter(esDemo);
  return [...locales, ...nubes, ...demo];
}

function nombreVisible(b) {
  if (b.name === "mock") return "Demo (resultados de prueba)";
  return b.name + (b.privacy === "cloud" ? " · nube" : "");
}

async function cargarBackends() {
  const body = await jsonFetch("/backends");
  BACKENDS = body.backends || [];
  const sel = $("backend");
  const ordenados = ordenBackends(BACKENDS);
  sel.innerHTML = ordenados
    .map((b) => `<option value="${esc(b.name)}">${esc(nombreVisible(b))}</option>`)
    .join("");
  const recordado = localStorage.getItem("agora-backend");
  if (recordado && ordenados.some((b) => b.name === recordado)) {
    sel.value = recordado;
  } else if (ordenados.length) {
    sel.value = ordenados[0].name;
  }
  if (!sel._guardado) {
    sel._guardado = true;
    sel.addEventListener("change", () => localStorage.setItem("agora-backend", sel.value));
  }
  renderModelos();
  fillRoles();
  chip("chip-backends", `${BACKENDS.length} backends`, BACKENDS.length ? "ok" : "err");
}

const PRUEBAS = {};  /* latencia y hora de la ultima prueba, por nombre */

function renderModelos() {
  const cont = $("lista-backends");
  if (!cont) return;
  /* B-11b: la lista sale solo de /backends. /catalog enriquece por nombre (lanzador
     y estado del probe) a los ya registrados; los presets sin registrar no pintan
     tarjeta: su sitio es el dialogo "Anadir modelo". */
  const catalog = new Map(CATALOG.map((c) => [c.name, c]));
  const lista = BACKENDS.map((b) => {
    const c = catalog.get(b.name) || {};
    const demo = b.name === "mock";
    return {
      name: b.name,
      label: demo ? "Demo (resultados de prueba)" : (c.label || b.name),
      familia: demo ? "demo" : (b.kind === "chat" ? "chat" : "tipado"),
      privacidad: demo ? "demo" : (b.privacy === "cloud" ? "nube" : "local"),
      url: b.base_url || "",
      clave: (b.clave && b.clave.origen) || "ninguna",
      clave_env: c.clave_env || "",
      lanzador: c.lanzador || "sin_lanzador",
      up: c.up === undefined ? null : c.up,
      demo,
    };
  });
  const reales = lista.filter((m) => !m.demo);
  if (!reales.length) {
    /* T-06: estado vacío de la vista. La demo no cuenta como modelo configurado. */
    cont.innerHTML = "";
    const texto = document.createElement("p");
    texto.className = "vacio";
    texto.textContent = "Todavía no hay modelos. Pulsa «Añadir modelo» para detectar "
      + "uno en este equipo o conectar uno en la nube.";
    const boton = document.createElement("button");
    boton.type = "button";
    boton.className = "primary";
    boton.textContent = "Añadir modelo";
    boton.addEventListener("click", () => abrirAltaModelo());
    cont.appendChild(texto);
    cont.appendChild(boton);
    return;
  }
  const ahora = horaCorta(Math.floor(Date.now() / 1000));
  cont.innerHTML = lista.map((m) => {
    const estado = m.up === true ? "vivo" : m.up === false ? "parado"
      : m.lanzador === "no_encontrado" ? "no instalado" : "sin comprobar";
    let acc = `<button class="ghost" type="button" data-test="${esc(m.name)}">Probar</button>`;
    if (m.privacidad !== "demo" && m.familia === "chat")
      acc += `<button class="ghost" type="button" data-traductor="${esc(m.name)}">Usar como traductor</button>`;
    if (m.privacidad !== "demo")
      acc += `<button class="ghost" type="button" data-decisor="${esc(m.name)}">Usar como decisor</button>`;
    if (m.lanzador === "ok")
      acc += `<button class="ghost" type="button" data-start="${esc(m.name)}">Arrancar</button>` +
             `<button class="quitar" type="button" data-stop="${esc(m.name)}">Detener</button>`;
    if (m.name !== "mock")
      acc += `<button class="quitar" type="button" data-quitar="${esc(m.name)}">Eliminar</button>`;
    return `<div class="tarjeta-modelo">
      <div class="modelo-nom">${esc(m.label)}</div>
      <div class="modelo-etiquetas">
        <span class="etiqueta etiqueta-${esc(m.privacidad)}">${esc(m.privacidad)}</span>
        ${m.demo ? "" : `<span class="etiqueta">${esc(m.familia)}</span>`}
        <span class="estado estado-${esc(estado.replace(" ", "-"))}">${esc(estado)}</span>
      </div>
      <div class="modelo-datos">
        <span class="mono url">${esc(m.url || "(sin URL)")}</span>
        <span class="mono" data-latencia="${esc(m.name)}">${esc((PRUEBAS[m.name] || {}).lat ?? "—")}</span>
        <span class="muted">clave: ${esc(m.clave)}${m.clave_env ? " · " + esc(m.clave_env) : ""}</span>
        <span class="muted" data-hora="${esc(m.name)}">${esc(ahora)}</span>
      </div>
      <div class="modelo-acciones">${acc}</div>
      <span class="muted" data-test-msg="${esc(m.name)}"></span>
    </div>`;
  }).join("");
  cont.querySelectorAll("[data-quitar]").forEach((btn) =>
    btn.addEventListener("click", () => delModelo(btn.getAttribute("data-quitar"))));
  cont.querySelectorAll("[data-test]").forEach((btn) =>
    btn.addEventListener("click", () => probarBackend(btn.getAttribute("data-test"))));
  cont.querySelectorAll("[data-start]").forEach((btn) =>
    btn.addEventListener("click", () => arrancarModelo(btn.getAttribute("data-start"))));
  cont.querySelectorAll("[data-stop]").forEach((btn) =>
    btn.addEventListener("click", () => pararModelo(btn.getAttribute("data-stop"))));
  cont.querySelectorAll("[data-decisor]").forEach((btn) =>
    btn.addEventListener("click", () => setDecisor(btn.getAttribute("data-decisor"))));
  cont.querySelectorAll("[data-traductor]").forEach((btn) =>
    btn.addEventListener("click", () => setTraductor(btn.getAttribute("data-traductor"))));
}

/* ------------------------------------------------ roles (B-14) */

let CHAT_BACKEND = "";                  /* traductor guardado en el perfil */
let ROLES_BASE = { traductor: "", decisor: "" };

function privacidadDe(name) {
  const b = BACKENDS.find((x) => x.name === name);
  if (!b) return "—";
  if (b.name === "mock") return "demo";
  return b.privacy === "cloud" ? "nube" : "local";
}

function refrescarRolesPrivacidad() {
  const selT = $("r-traductor");
  const selD = $("r-decisor");
  if (!selT || !selD) return;
  const partes = [`traductor: ${privacidadDe(selT.value)} · decisor: ${privacidadDe(selD.value)}`];
  if (privacidadDe(selT.value) === "nube") {
    const host = hostDe((BACKENDS.find((x) => x.name === selT.value) || {}).base_url || "");
    partes.push(`el texto que escribas se enviará a ${host}`);
  }
  $("roles-privacidad").textContent = partes.join(" — ");
}

function rolesHanCambiado() {
  return $("r-traductor").value !== ROLES_BASE.traductor ||
         $("r-decisor").value !== ROLES_BASE.decisor;
}

function marcarGuardarRoles() {
  $("r-save").disabled = !rolesHanCambiado();
}

function fillRoles() {
  const selT = $("r-traductor");
  const selD = $("r-decisor");
  if (!selT || !selD) return;
  const traductores = BACKENDS.filter((b) => b.kind === "chat");
  selT.innerHTML = traductores.length
    ? traductores.map((b) => `<option value="${esc(b.name)}">${esc(nombreVisible(b))}</option>`).join("")
    : '<option value="" disabled>No hay ningún modelo de chat dado de alta</option>';
  const decisores = ordenBackends(BACKENDS);
  selD.innerHTML = decisores.length
    ? decisores.map((b) => `<option value="${esc(b.name)}">${esc(nombreVisible(b))}</option>`).join("")
    : '<option value="" disabled>No hay modelos configurados</option>';
  const recordado = localStorage.getItem("agora-backend");
  selD.value = recordado && decisores.some((b) => b.name === recordado)
    ? recordado
    : (decisores[0] ? decisores[0].name : "");
  if (traductores.some((b) => b.name === CHAT_BACKEND)) selT.value = CHAT_BACKEND;
  ROLES_BASE = { traductor: selT.value, decisor: selD.value };
  if (!selT._guardado) {
    selT._guardado = true;
    selT.addEventListener("change", () => { marcarGuardarRoles(); refrescarRolesPrivacidad(); });
    selD.addEventListener("change", () => { marcarGuardarRoles(); refrescarRolesPrivacidad(); });
  }
  refrescarRolesPrivacidad();
  marcarGuardarRoles();
}

async function setTraductor(name) {
  const msg = document.querySelector(`[data-test-msg="${name}"]`);
  if (msg) msg.textContent = "poniendo el traductor...";
  try {
    const d = await jsonFetch("/v1/chat/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ backend: name }),
    });
    CHAT_BACKEND = name;
    const selT = $("r-traductor");
    if (selT) selT.value = name;
    ROLES_BASE.traductor = name;
    marcarGuardarRoles();
    refrescarRolesPrivacidad();
    $("c-detected").textContent = d.vivo ? "traductor: vivo" : "traductor no accesible";
    if (msg) msg.textContent = d.vivo ? `traductor: ${name} (vivo)` : `traductor ${name} guardado, sin respuesta`;
  } catch (e) {
    if (msg) msg.textContent = "error: " + e.message;
  }
}

function setDecisor(name) {
  try {
    localStorage.setItem("agora-backend", name);
  } catch (e) { /* almacenamiento bloqueado */ }
  const sel = $("backend");
  if (sel && [...sel.options].some((o) => o.value === name)) sel.value = name;
  const selD = $("r-decisor");
  if (selD) selD.value = name;
  ROLES_BASE.decisor = name;
  marcarGuardarRoles();
  refrescarRolesPrivacidad();
  const msg = document.querySelector(`[data-test-msg="${name}"]`);
  if (msg) msg.textContent = "decisor por defecto: " + name;
}

async function guardarRoles() {
  const t = $("r-traductor").value;
  const d = $("r-decisor").value;
  $("r-msg").textContent = "guardando roles...";
  if (t && t !== ROLES_BASE.traductor) await setTraductor(t);
  if (d && d !== ROLES_BASE.decisor) setDecisor(d);
  $("r-msg").textContent = "";
  aviso("Roles guardados", "ok");
}

const botonRoles = document.getElementById("r-save");
if (botonRoles) botonRoles.addEventListener("click", guardarRoles);

/* T-05: el resultado de "Probar" se queda en la tarjeta y además avisa arriba. */
function motivoCorto(texto) {
  const t = String(texto || "").replace(/\s+/g, " ").trim();
  return t.length > 120 ? t.slice(0, 117) + "..." : t;
}

async function probarBackend(name) {
  const msg = document.querySelector(`[data-test-msg="${name}"]`);
  if (msg) msg.textContent = "probando...";
  const ahora = horaCorta(Math.floor(Date.now() / 1000));
  try {
    const d = await jsonFetch(`/v1/backends/${encodeURIComponent(name)}/test`, { method: "POST" });
    if (msg) msg.textContent = d.ok
      ? `Responde en ${d.latency_ms} ms`
      : `No responde: ${motivoCorto(d.error)}`;
    if (d.ok) PRUEBAS[name] = { lat: d.latency_ms, hora: ahora };
    const lat = document.querySelector(`[data-latencia="${name}"]`);
    if (lat && d.ok) lat.textContent = d.latency_ms + " ms";
    const hora = document.querySelector(`[data-hora="${name}"]`);
    if (hora) hora.textContent = ahora;
    aviso(d.ok ? `${name}: responde en ${d.latency_ms} ms` : `${name}: no responde`,
          d.ok ? "ok" : "err");
  } catch (e) {
    if (msg) msg.textContent = `No responde: ${motivoCorto(e.message)}`;
    const hora = document.querySelector(`[data-hora="${name}"]`);
    if (hora) hora.textContent = ahora;
    aviso(`${name}: no responde`, "err");
  }
}

async function cargarCatalogo(inicial = false) {
  const d = await jsonFetch("/catalog");
  CATALOG = d.catalog || [];
  await cargarPresets();
  if (inicial) aplicarPreset();  // no pisar lo que el usuario esta escribiendo
  renderServidores();
}

/* ------------------------------------------------ alta de nube (B-13) */

let PRESETS = [];                    /* /v1/providers/presets */
let HOSTS_AUTORIZADOS = new Set();   /* allowlist de nube real */

function hostDe(url) {
  try {
    return new URL(url).hostname.toLowerCase();
  } catch (e) {
    return "";
  }
}

async function cargarHosts() {
  try {
    const d = await jsonFetch("/v1/providers/hosts");
    HOSTS_AUTORIZADOS = new Set((d.hosts || []).map((h) => String(h.host).toLowerCase()));
  } catch (e) {
    HOSTS_AUTORIZADOS = new Set();
  }
}

async function cargarPresets() {
  const d = await jsonFetch("/v1/providers/presets");
  PRESETS = d.presets || [];
  await cargarHosts();
  const sel = $("m-preset");
  const previo = sel.value;
  sel.innerHTML = PRESETS
    .map((p) => `<option value="${esc(p.id)}">${esc(p.etiqueta)}</option>`).join("") +
    '<option value="">personalizado...</option>';
  if (previo) sel.value = previo;
}

/* Estado de la variable de clave y del host del preset elegido (B-13). */
function estadoDeAltaNube(p) {
  const env = $("m-key-env");
  const hostPar = $("m-key-host");
  const add = $("m-add");
  if (!env || !hostPar || !add) return;
  hostPar.innerHTML = "";
  if (!p) {
    env.textContent = "Variable de clave: — (estado: sin comprobar)";
    hostPar.textContent = "Host a autorizar: —";
    add.disabled = false;
    return;
  }
  env.textContent = p.clave_env
    ? `Variable de clave: ${p.clave_env}: ${p.clave_presente ? "presente" : "ausente"}`
    : "Variable de clave: no hace falta (servidor local)";
  if (p.privacidad !== "nube") {
    hostPar.textContent = "Privacidad: local (loopback). Nada sale del equipo.";
    add.disabled = false;
    return;
  }
  const host = hostDe(p.base_url);
  if (HOSTS_AUTORIZADOS.has(host)) {
    hostPar.textContent = `Host autorizado: ${host}`;
    add.disabled = false;
    return;
  }
  hostPar.textContent = `Host sin autorizar: ${host}. AGORA no lo usará hasta que lo autorices.`;
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "ghost";
  btn.textContent = `Autorizar ${host}`;
  btn.addEventListener("click", () => autorizarHost(host));
  hostPar.appendChild(btn);
  add.disabled = true;
}

async function autorizarHost(host) {
  const ok = await confirmAction(
    `Autorizar ${host}`,
    `AGORA podrá enviar estados a ${host}. La autorización queda registrada en el log de auditoría.`
  );
  if (!ok) return;
  try {
    await jsonFetch("/v1/providers/hosts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ host, confirm: true }),
    });
    await cargarHosts();
    estadoDeAltaNube(PRESETS.find((x) => x.id === $("m-preset").value));
    $("m-msg").textContent = "";
    aviso(`Host ${host} autorizado`, "ok");
  } catch (e) {
    $("m-msg").textContent = "error al autorizar: " + e.message;
  }
}

function renderServidores() {
  const cont = $("servidores-lista") || $("servidores");
  cont.innerHTML = CATALOG.map((c) => {
    const estado = c.up === true ? "arriba" : c.up === false ? "parado" : "sin probe";
    const cls = c.up === true ? "local" : c.up === false ? "cloud" : "";
    const botones = c.configurado
      ? `<button class="ghost" data-start="${esc(c.name)}" type="button">Levantar</button>` +
        `<button class="quitar" data-stop="${esc(c.name)}" type="button">Detener</button>`
      : '<span class="muted">(sin lanzador)</span>';
    return `<div class="modelo"><span class="nom">${esc(c.label)}</span>` +
           `<span class="badge ${cls}">${esc(estado)}</span>${botones}</div>`;
  }).join("");
  cont.querySelectorAll("[data-start]").forEach((b) =>
    b.addEventListener("click", () => arrancarModelo(b.getAttribute("data-start")))
  );
  cont.querySelectorAll("[data-stop]").forEach((b) =>
    b.addEventListener("click", () => pararModelo(b.getAttribute("data-stop")))
  );
}

async function arrancarModelo(name) {
  $("m-msg").textContent = `levantando ${name}...`;
  try {
    const d = await jsonFetch(`/models/${encodeURIComponent(name)}/start`, { method: "POST" });
    $("m-msg").textContent = "";
    aviso(`${name} levantado: ${d.msg || "lanzado"}`, "ok");
  } catch (e) {
    $("m-msg").textContent = "error: " + e.message;
  }
  setTimeout(() => cargarCatalogo(false), 6000);
}

async function pararModelo(name) {
  const ok = await confirmAction(
    "Detener " + name,
    `Se ejecutará taskkill sobre el proceso que escuche en el puerto del modelo ${name}. ` +
    "La acción queda registrada en el log de auditoría."
  );
  if (!ok) return;
  $("m-msg").textContent = `parando ${name}...`;
  try {
    const d = await jsonFetch(`/models/${encodeURIComponent(name)}/stop`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirm: true }),
    });
    const pids = (d.parados || []).join(", ") || "ninguno";
    $("m-msg").textContent = "";
    aviso(`${name} parado: puerto ${d.puerto ?? "?"}, procesos parados ${pids}`, "ok");
  } catch (e) {
    $("m-msg").textContent = "error: " + e.message;
  }
  setTimeout(() => cargarCatalogo(false), 3000);
}

function aplicarPreset() {
  const p = PRESETS.find((x) => x.id === $("m-preset").value) ||
            CATALOG.find((x) => x.name === $("m-preset").value);
  if (!p) {
    $("m-key-label").style.display = "";
    estadoDeAltaNube(null);
    return;
  }
  $("m-nombre").value = p.id || p.name;
  $("m-url").value = p.base_url || "";
  const necesitaClave = Boolean(p.clave_env || p.needs_key);
  $("m-key-label").style.display = necesitaClave ? "" : "none";
  $("m-key").placeholder = necesitaClave
    ? "clave de la API (opcional si está en el entorno)"
    : "no hace falta (local)";
  estadoDeAltaNube(p);
}

async function addModelo() {
  const nombre = $("m-nombre").value.trim();
  if (!nombre) {
    $("m-msg").textContent = "pon un nombre";
    return;
  }
  const preset = PRESETS.find((x) => x.id === $("m-preset").value) ||
                 CATALOG.find((x) => x.name === $("m-preset").value) || null;
  const kind = preset ? preset.kind : "http";
  const body = {
    name: nombre,
    kind,
    base_url: kind === "mock" ? null : $("m-url").value.trim() || null,
    api_key: $("m-key").value.trim() || null,
    model: preset && preset.model ? preset.model : null,
  };
  if (preset && preset.clave_env && !body.api_key && !preset.clave_presente) {
    $("m-msg").textContent = `la variable ${preset.clave_env} no está en el entorno; ` +
      "pega la clave en Avanzado o define la variable";
    return;
  }
  if (preset && preset.privacidad === "nube" && !HOSTS_AUTORIZADOS.has(hostDe(preset.base_url))) {
    $("m-msg").textContent = "autoriza primero el host de la nube";
    return;
  }
  $("m-msg").textContent = "guardando...";
  try {
    await jsonFetch("/backends", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    $("m-msg").textContent = "";
    aviso("Modelo guardado y persistido", "ok");
    await cargarBackends();
  } catch (e) {
    $("m-msg").textContent = "error: " + e.message;
  }
}

async function delModelo(name) {
  try {
    await jsonFetch("/backends/" + encodeURIComponent(name), { method: "DELETE" });
    await cargarBackends();
  } catch (e) {
    $("m-msg").textContent = "error: " + e.message;
  }
}

async function cargarChatConfig() {
  const d = await jsonFetch("/v1/chat/config");
  const cfg = d.config || {};
  CHAT_BACKEND = cfg.backend || "";
  $("c-url").value = cfg.base_url || "";
  $("c-timeout").value = cfg.timeout || 180;
  const models = d.models || [];
  $("c-model").innerHTML = (models.length ? models : [cfg.model || "(auto)"])
    .map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("");
  if (cfg.model) $("c-model").value = cfg.model;
  $("c-msg").textContent = d.vivo ? "traductor vivo" : "traductor no accesible";
  /* B-14: el estado del traductor va junto al desplegable de Roles, no en el dialogo. */
  $("c-detected").textContent = d.vivo
    ? "traductor: vivo (" + (cfg.backend || cfg.base_url || "sin configurar") + ")"
    : "traductor: no accesible (" + (cfg.backend || cfg.base_url || "sin configurar") + ")";
  /* R-04 (excepción declarada, 1 línea): la línea la pinta decidir.js. */
  pintarTraductor(cfg, d.vivo);
}

async function guardarChat() {
  const url = $("c-url").value.trim();
  if (!url) { $("c-msg").textContent = "pon una URL (ej. http://127.0.0.1:8080)"; return; }
  $("c-msg").textContent = "guardando...";
  try {
    const d = await jsonFetch("/v1/chat/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        base_url: url,
        model: $("c-model").value === "(auto)" ? null : $("c-model").value,
        timeout: Number($("c-timeout").value) || 180,
      }),
    });
    $("c-msg").textContent = "";
    aviso(d.vivo ? "Traductor guardado, el servidor responde" : "Traductor guardado, pero el servidor no responde", d.vivo ? "ok" : "aviso");
    const models = d.models || [];
    if (models.length) $("c-model").innerHTML = models.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("");
  } catch (e) {
    $("c-msg").textContent = "error: " + e.message;
  }
}

/* ------------------------------------------------ alta local (B-12) */

let DETECTADOS = [];
let PILOOP_MODELOS = [];

/* nombre de backend propuesto: <preset>-<modelo>, saneado al patron de nombres */
function nombrePropuesto(preset, modelo) {
  return slug(`${preset || "local"}-${modelo || ""}`) || "modelo";
}

function renderDetectados() {
  const cont = $("detectados");
  if (!cont) return;
  if (!DETECTADOS.length) {
    cont.innerHTML = '<p class="muted">No se ha encontrado ningún servidor en loopback. ' +
      'Pulsa Detectar otra vez, arranca el servidor o escribe la URL en ' +
      '"Avanzado: traductor por URL".</p>';
    return;
  }
  cont.innerHTML = DETECTADOS.map((d, i) => {
    const piloop = PILOOP_MODELOS.find((p) => p.puerto === d.puerto);
    const extras = [];
    if (piloop) {
      if (piloop.vram_gb) extras.push(`VRAM ${piloop.vram_gb} GB`);
      if (piloop.comparte_gpu) extras.push("comparte GPU");
    }
    const modelos = d.modelos || [];
    const selector = modelos.length
      ? `<label>Modelo <select class="mono" data-detect-modelo="${esc(d.puerto)}">` +
        modelos.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("") +
        "</select></label>"
      : "";
    const accion = d.registrado
      ? `<span class="muted">ya añadido como ${esc(d.nombre_registrado || d.puerto)}</span>`
      : `<button class="primary" type="button" data-detect-add="${i}">Añadir</button>`;
    return `<div class="tarjeta-modelo detectado">
      <div class="modelo-nom">${esc((d.preset || "local") + " · puerto " + d.puerto)}</div>
      <div class="modelo-etiquetas">
        <span class="etiqueta etiqueta-local">local</span>
        <span class="etiqueta">${esc(d.familia)}</span>
        ${extras.map((x) => `<span class="etiqueta">${esc(x)}</span>`).join("")}
      </div>
      <div class="modelo-datos">
        <span class="mono url">${esc(d.base_url)}</span>
        ${selector}
      </div>
      <div class="modelo-acciones">${accion}</div>
    </div>`;
  }).join("");
  cont.querySelectorAll("[data-detect-add]").forEach((b) =>
    b.addEventListener("click", () => anadirDetectado(Number(b.getAttribute("data-detect-add"))))
  );
}

async function detectarModelos() {
  const msg = $("c-msg");
  msg.textContent = "buscando servidores de modelo en loopback...";
  try {
    const d = await jsonFetch("/v1/providers/detect");
    const p = await jsonFetch("/models/servidores-piloop").catch(() => ({ servidores: [] }));
    PILOOP_MODELOS = p.servidores || [];
    DETECTADOS = d.detectados || [];
    renderDetectados();
    msg.textContent = DETECTADOS.length
      ? `${DETECTADOS.length} servidores vivos (los de Piloop incluyen su VRAM)`
      : "ninguno vivo";
  } catch (e) {
    msg.textContent = "error: " + e.message;
  }
}

async function anadirDetectado(i) {
  const d = DETECTADOS[i];
  if (!d) return;
  const sel = document.querySelector(`[data-detect-modelo="${d.puerto}"]`);
  const modelo = sel ? sel.value : "";
  const nombre = nombrePropuesto(d.preset || d.familia, modelo || String(d.puerto));
  const msg = $("c-msg");
  msg.textContent = "guardando " + nombre + "...";
  try {
    await jsonFetch("/backends", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: nombre,
        kind: d.kind || "chat",
        base_url: d.base_url,
        model: modelo || null,
        api_key: null,
      }),
    });
    msg.textContent = "";
    aviso(nombre + " añadido y listo para usar", "ok");
    await cargarBackends();
    await cargarCatalogo(false);
    await detectarModelos();
  } catch (e) {
    msg.textContent = "error: " + e.message;
  }
}

/* El boton Detectar del dialogo pasa por la deteccion de proveedores (B-12).
   app.js sigue llamando a escanearChat. */
function escanearChat() {
  return detectarModelos();
}

/* ------------------------------------------------ alta de modelo (dialogo) */

/* initTabs (app.js) captura cualquier .tab del DOM: las pestañas del dialogo
   pasan a .pestana para no colisionar con las de las vistas. */
function abrirAltaModelo() {
  const dlg = $("alta-modelo");
  if (dlg) dlg.showModal();
}

function marcarPestanaAlta(id) {
  document.querySelectorAll("#alta-modelo [role=tab]").forEach((t) => {
    const on = t.id === id;
    t.classList.toggle("active", on);
    t.setAttribute("aria-selected", on ? "true" : "false");
  });
  ["alta-local", "alta-nube"].forEach((p) => {
    document.getElementById(p).hidden = p !== id.replace("tab-", "");
  });
}

/* initTabs (app.js) captura cualquier .tab del DOM: las pestañas del dialogo
   pasan a .pestana para no colisionar con las de las vistas. Aqui no se puede usar
   la $ de app.js: util.js y modelos.js corren antes que app.js. */
const botonAlta = document.getElementById("alta-btn");
if (botonAlta) botonAlta.addEventListener("click", abrirAltaModelo);
["alta-tab-local", "alta-tab-nube"].forEach((id) => {
  const b = document.getElementById(id);
  if (!b) return;
  b.classList.remove("tab");
  b.classList.add("pestana");
  b.addEventListener("click", () => marcarPestanaAlta(id));
});

async function cargarLogs() {
  try {
    const d = await jsonFetch("/v1/logs?lines=120");
    $("logs").textContent = (d.lines || []).join("\n") || "(sin líneas todavía)";
    $("logs-msg").textContent = "actualizado " + new Date().toLocaleTimeString("es-ES");
  } catch (e) {
    $("logs-msg").textContent = "error: " + e.message;
  }
}

/* ---------------------------------------------------------- informe PDF */
