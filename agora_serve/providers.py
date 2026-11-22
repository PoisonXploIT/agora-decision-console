"""providers.py - catalogo de proveedores de modelo como datos, no como codigo (B-01).

Un "proveedor" es donde vive un modelo. Dos familias:

  - tipado nativo  : API TypeSafe /v1/systemone (LAYA, JEV y cualquier compatible)
  - chat compatible OpenAI : /v1/chat/completions (llama.cpp, Ollama, LM Studio,
                             vLLM, los LLM de Piloop, OpenRouter, OpenAI...)

Solo stdlib. No importa app.py. La ruta del registro de Piloop se lee de la
variable AGORA_PILOOP_MODELOS; el valor por defecto aparece una sola vez aqui.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

PRESETS: list[dict[str, Any]] = [
    {
        "id": "laya",
        "etiqueta": "LAYA v2 (local, CPU)",
        "familia": "tipado",
        "kind": "http",
        "base_url": "http://127.0.0.1:8787",
        "privacidad": "local",
        "clave_env": "",
        "nota": "decisor tipado; la clave se lee del entorno del servidor",
    },
    {
        "id": "jev",
        "etiqueta": "JEV / TypeSafe (nube)",
        "familia": "tipado",
        "kind": "http",
        "base_url": "https://api.typesafe.ai",
        "privacidad": "nube",
        "clave_env": "JEV_API_KEY",
        "nota": "API tipada; requiere consentimiento de nube",
    },
    {
        "id": "llamacpp",
        "etiqueta": "llama.cpp (local)",
        "familia": "chat",
        "kind": "chat",
        "base_url": "http://127.0.0.1:8080",
        "privacidad": "local",
        "clave_env": "",
        "nota": "Strata y los servidores OpenAI-compatible de Piloop",
    },
    {
        "id": "ollama",
        "etiqueta": "Ollama (local)",
        "familia": "chat",
        "kind": "chat",
        "base_url": "http://127.0.0.1:11434",
        "privacidad": "local",
        "clave_env": "",
        "nota": "",
    },
    {
        "id": "lmstudio",
        "etiqueta": "LM Studio (local)",
        "familia": "chat",
        "kind": "chat",
        "base_url": "http://127.0.0.1:1234",
        "privacidad": "local",
        "clave_env": "",
        "nota": "",
    },
    {
        "id": "vllm",
        "etiqueta": "vLLM (local)",
        "familia": "chat",
        "kind": "chat",
        "base_url": "http://127.0.0.1:8000",
        "privacidad": "local",
        "clave_env": "",
        "nota": "",
    },
    {
        "id": "openrouter",
        "etiqueta": "OpenRouter (nube)",
        "familia": "chat",
        "kind": "chat",
        "base_url": "https://openrouter.ai/api/v1",
        "privacidad": "nube",
        "clave_env": "OPENROUTER_API_KEY",
        "nota": "muchos modelos; el host hay que autorizarlo",
    },
    {
        "id": "openai",
        "etiqueta": "OpenAI (nube)",
        "familia": "chat",
        "kind": "chat",
        "base_url": "https://api.openai.com/v1",
        "privacidad": "nube",
        "clave_env": "OPENAI_API_KEY",
        "nota": "el host hay que autorizarlo",
    },
    {
        "id": "openai-compatible",
        "etiqueta": "Compatible OpenAI (URL libre)",
        "familia": "chat",
        "kind": "chat",
        "base_url": "",
        "privacidad": "local",
        "clave_env": "",
        "nota": "servidor propio: se escribe la URL al darlo de alta",
    },
]

# Puertos de los servidores tipados; el resto de locales se consideran chat.
PUERTOS_TIPADOS = {8787}
PILOOP_RUTA_ENV = "AGORA_PILOOP_MODELOS"
_TIMEOUT = 1.0


def presets() -> list[dict[str, Any]]:
    """Copia del catalogo de presets (los ids son unicos)."""
    return [dict(p) for p in PRESETS]


def catalogo_compat() -> list[dict[str, Any]]:
    """PRESETS en el formato antiguo que usa /catalog y la consola.

    Sustituye la lista CATALOG escrita a fuego en app.py. Se va el antiguo
    "LLM de chat :8099" y el label "LAYAA v2" queda como "LAYA v2".
    """
    out = []
    for p in PRESETS:
        if not p["base_url"]:
            continue
        out.append({
            "name": p["id"],
            "label": p["etiqueta"],
            "kind": p["kind"],
            "base_url": p["base_url"],
            "needs_key": bool(p["clave_env"]),
            "privacy": "cloud" if p["privacidad"] == "nube" else "local",
            "familia": p["familia"],
            "clave_env": p["clave_env"],
        })
    return out


def _get_json(url: str, timeout: float = _TIMEOUT) -> Any | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            code = getattr(r, "status", 200)
            if not (200 <= code < 400):
                return None
            return json.loads(r.read().decode("utf-8", "replace"))
    except (urllib.error.URLError, OSError, ValueError):
        return None


def _modelos_de(models: Any) -> list[str]:
    if not isinstance(models, dict):
        return []
    data = models.get("data") or models.get("models") or []
    if not isinstance(data, list):
        return []
    out = []
    for item in data:
        if isinstance(item, dict):
            nombre = item.get("id") or item.get("name") or item.get("model")
            if nombre:
                out.append(str(nombre))
        elif item:
            out.append(str(item))
    return out


def detectar_locales(puertos: list[int] | None = None) -> list[dict[str, Any]]:
    """Prueba /v1/models y /health en loopback (timeout 1 s) y devuelve lo vivo.

    No instala ni arranca nada: solo mira.
    """
    puertos = puertos or puertos_por_defecto()
    vivos: list[dict[str, Any]] = []
    for puerto in sorted({int(p) for p in puertos if p}):
        base = f"http://127.0.0.1:{puerto}"
        models = _get_json(base + "/v1/models")
        health = _get_json(base + "/health")
        if models is None and health is None:
            continue
        preset = next((p for p in PRESETS if urlsplit(p["base_url"]).port == puerto), None)
        familia = "tipado" if puerto in PUERTOS_TIPADOS else (preset["familia"] if preset else "chat")
        vivos.append({
            "base_url": base,
            "puerto": puerto,
            "familia": familia,
            "kind": "http" if familia == "tipado" else "chat",
            "modelos": _modelos_de(models),
            "salud": health is not None,
            "preset": preset["id"] if preset else None,
        })
    return vivos


def piloop_ruta() -> Path:
    """Ruta del registro de modelos de Piloop (una sola vez, por variable)."""
    env = os.environ.get(PILOOP_RUTA_ENV, "").strip()
    if env:
        return Path(env)
    return Path.home() / "AI" / "piloop-proyectos" / "buzon" / "modelos.json"


def importar_piloop(ruta: str | Path | None = None) -> list[dict[str, Any]]:
    """Lee el registro de modelos de Piloop. Solo lee: no arranca nada.

    Devuelve [] si el fichero no existe o no tiene la forma esperada.
    """
    path = Path(ruta) if ruta else piloop_ruta()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    modelos = data.get("modelos") if isinstance(data, dict) else None
    if not isinstance(modelos, list):
        return []
    out = []
    for m in modelos:
        if not isinstance(m, dict) or not m.get("puerto"):
            continue
        out.append({
            "id": str(m.get("id") or m.get("provider") or f"piloop-{m['puerto']}").lower(),
            "nombre": str(m.get("nombre") or m.get("id") or ""),
            "puerto": int(m["puerto"]),
            "model": str(m.get("model") or ""),
            "vram_gb": float(m.get("vram_gb") or 0.0),
            "vision": bool(m.get("vision", False)),
            "auto_start": str(m.get("auto_start") or ""),
            "auto_stop": list(m.get("auto_stop") or []),
        })
    return out


def puertos_por_defecto() -> list[int]:
    """Puertos de los presets locales + los de los modelos de Piloop."""
    puertos = [int(urlsplit(p["base_url"]).port) for p in PRESETS
               if p["privacidad"] == "local" and p["base_url"]]
    puertos += [m["puerto"] for m in importar_piloop()]
    return sorted(set(puertos))
