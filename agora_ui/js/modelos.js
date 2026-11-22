/* AGORA UI - modelos (fase 2: vista correspondiente) */

async function cargarBackends() {
  const body = await jsonFetch("/backends");
  BACKENDS = body.backends || [];
  const sel = $("backend");
  const decisiones = BACKENDS.filter((b) => b.kind !== "chat");
  const esDemo = (b) => b.name === "mock";
  const locales = decisiones.filter((b) => !esDemo(b) && b.privacy === "local");
  const nubes = decisiones.filter((b) => !esDemo(b) && b.privacy === "cloud");
  const demo = decisiones.filter(esDemo);
  const etiqueta = (b) => (esDemo(b)
    ? "Demo (resultados de prueba)"
    : esc(b.name) + (b.privacy === "cloud" ? " · nube" : ""));
  sel.innerHTML = [...locales, ...nubes, ...demo]
    .map((b) => `<option value="${esc(b.name)}">${etiqueta(b)}</option>`)
    .join("");
  const recordado = localStorage.getItem("agora-backend");
  if (recordado && decisiones.some((b) => b.name === recordado)) {
    sel.value = recordado;
  } else if (locales.length) {
    sel.value = locales[0].name;
  } else if (demo.length) {
    sel.value = demo[0].name;
  }
  if (!sel._guardado) {
    sel._guardado = true;
    sel.addEventListener("change", () => localStorage.setItem("agora-backend", sel.value));
  }
  renderModelos();
  chip("chip-backends", `${BACKENDS.length} backends`, BACKENDS.length ? "ok" : "err");
}

function renderModelos() {
  const cont = $("lista-backends");
  if (!BACKENDS.length) {
    cont.innerHTML = '<p class="muted">(sin backends)</p>';
    return;
  }
  cont.innerHTML = BACKENDS.map(
    (b) => `
    <div class="modelo">
      <span class="nom">${esc(b.name)}</span>
      <span class="badge ${b.privacy === "cloud" ? "cloud" : "local"}">${esc(b.privacy)}</span>
      <span class="badge">${esc(b.kind)}</span>
      <span class="url">${esc(b.base_url || "(sin URL)")}</span>
      ${b.name === "mock" ? '<span class="muted">fijo</span>' : `<button class="quitar" data-quitar="${esc(b.name)}" type="button">quitar</button>`}
      <button class="ghost" data-test="${esc(b.name)}" type="button">probar</button>
      <span class="muted" data-test-msg="${esc(b.name)}"></span>
    </div>`
  ).join("");
  cont.querySelectorAll("[data-quitar]").forEach((btn) => {
    btn.addEventListener("click", () => delModelo(btn.getAttribute("data-quitar")));
  });
  cont.querySelectorAll("[data-test]").forEach((btn) => {
    btn.addEventListener("click", () => probarBackend(btn.getAttribute("data-test")));
  });
}

async function probarBackend(name) {
  const msg = document.querySelector(`[data-test-msg="${name}"]`);
  if (msg) msg.textContent = "probando...";
  try {
    const d = await jsonFetch(`/v1/backends/${encodeURIComponent(name)}/test`, { method: "POST" });
    if (msg) msg.textContent = d.ok
      ? `vivo (${d.latency_ms} ms, modelo ${d.model})`
      : `NO: ${d.error}`;
  } catch (e) {
    if (msg) msg.textContent = "error: " + e.message;
  }
}

async function cargarCatalogo(inicial = false) {
  const d = await jsonFetch("/catalog");
  CATALOG = d.catalog || [];
  const previo = $("m-preset").value;
  const presets = CATALOG.filter((c) => c.kind !== "chat");
  $("m-preset").innerHTML =
    presets.map((c) => `<option value="${esc(c.name)}">${esc(c.label)}</option>`).join("") +
    '<option value="">personalizado...</option>';
  if (previo) $("m-preset").value = previo;
  if (inicial) aplicarPreset();  // no pisar lo que el usuario esta escribiendo
  renderServidores();
}

function renderServidores() {
  const cont = $("servidores");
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
    $("m-msg").textContent = `${name}: ${d.msg || "lanzado"}`;
  } catch (e) {
    $("m-msg").textContent = "error: " + e.message;
  }
  setTimeout(() => cargarCatalogo(false), 6000);
}

async function pararModelo(name) {
  const ok = await confirmAction(
    "Detener " + name,
    `Se ejecutara taskkill sobre el proceso que escuche en el puerto del modelo ${name}. ` +
    "La accion queda registrada en el log de auditoria."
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
    $("m-msg").textContent = `${name}: puerto ${d.puerto ?? "?"}, pids parados ${pids}`;
  } catch (e) {
    $("m-msg").textContent = "error: " + e.message;
  }
  setTimeout(() => cargarCatalogo(false), 3000);
}

function aplicarPreset() {
  const c = CATALOG.find((x) => x.name === $("m-preset").value);
  if (!c) {
    $("m-key-label").style.display = "";
    return;
  }
  $("m-nombre").value = c.name;
  $("m-url").value = c.base_url || "";
  $("m-key-label").style.display = c.needs_key ? "" : "none";
  $("m-key").placeholder = c.needs_key ? "clave de la API" : "no hace falta (local)";
}

async function addModelo() {
  const nombre = $("m-nombre").value.trim();
  if (!nombre) {
    $("m-msg").textContent = "pon un nombre";
    return;
  }
  const preset = CATALOG.find((x) => x.name === $("m-preset").value) || null;
  const kind = preset ? preset.kind : "http";
  const body = {
    name: nombre,
    kind,
    base_url: kind === "mock" ? null : $("m-url").value.trim() || null,
    api_key: $("m-key").value.trim() || null,
    model: preset && preset.model ? preset.model : null,
  };
  if (preset && preset.needs_key && !body.api_key) {
    $("m-msg").textContent = "esta API necesita clave";
    return;
  }
  $("m-msg").textContent = "guardando...";
  try {
    await jsonFetch("/backends", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    $("m-msg").textContent = "guardado y persistido";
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
  $("c-url").value = cfg.base_url || "";
  $("c-timeout").value = cfg.timeout || 180;
  const models = d.models || [];
  $("c-model").innerHTML = (models.length ? models : [cfg.model || "(auto)"])
    .map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("");
  if (cfg.model) $("c-model").value = cfg.model;
  $("c-msg").textContent = d.vivo ? "traductor vivo" : "traductor NO accesible";
  $("c-detected").textContent = "LLM locales detectados: " +
    ((d.detectados || []).length
      ? (d.detectados || []).map((x) => `${x.label} ${x.base_url} (${(x.models || []).join(", ") || "sin modelos"})`).join(" | ")
      : "ninguno (llama.cpp, Ollama, LM Studio, Strata)");
  $("ask-info").textContent = `Traductor: ${cfg.base_url} modelo ${cfg.model || "(auto)"}. ` +
    "El LLM compila la pregunta y propone quien responde; el codigo valida la propuesta.";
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
    $("c-msg").textContent = d.vivo ? "guardado; el servidor responde" : "guardado, pero el servidor no responde";
    const models = d.models || [];
    if (models.length) $("c-model").innerHTML = models.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("");
  } catch (e) {
    $("c-msg").textContent = "error: " + e.message;
  }
}

async function escanearChat() {
  $("c-msg").textContent = "buscando LLM locales...";
  try {
    const d = await jsonFetch("/v1/chat/config");
    const vivos = d.detectados || [];
    $("c-detected").textContent = "LLM locales detectados: " +
      (vivos.length ? vivos.map((x) => `${x.label} ${x.base_url} (${(x.models || []).join(", ") || "sin modelos"})`).join(" | ") : "ninguno");
    if (vivos.length && !$("c-url").value.trim()) {
      $("c-url").value = vivos[0].base_url;
      $("c-model").innerHTML = (vivos[0].models || ["(auto)"]).map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("");
    }
    $("c-msg").textContent = vivos.length ? `${vivos.length} servidores vivos` : "ninguno vivo";
  } catch (e) {
    $("c-msg").textContent = "error: " + e.message;
  }
}

async function cargarLogs() {
  try {
    const d = await jsonFetch("/v1/logs?lines=120");
    $("logs").textContent = (d.lines || []).join("\n") || "(sin lineas todavia)";
    $("logs-msg").textContent = "actualizado " + new Date().toLocaleTimeString("es-ES");
  } catch (e) {
    $("logs-msg").textContent = "error: " + e.message;
  }
}

/* ---------------------------------------------------------- informe PDF */
