"""agora_serve - servicio FastAPI de AGORA.

Endpoints:

- GET    /health             -> {"ok": true, ...}
- GET    /backends           -> fichas BackendInfo de los backends registrados
- POST   /v1/decide          -> Decision (un backend; por defecto 'mock')
- POST   /v1/decide/compare  -> Decision por backend + acuerdo entre ellos
- GET    /v1/packs           -> packs cargados (F5: agora_serve/packs.py)
- GET    /v1/runs            -> historial de decisiones en memoria
- DELETE /v1/runs            -> limpia el historial

La respuesta JSON conserva el orden de insercion de las probabilidades
(orden canonico de criterios): nunca sort_keys.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from agora_adapters import MockAdapter
from agora_core.schemas import (  # noqa: F401
    BackendInfo,
    Decision,
    DecisionRequest,
    Question,
)
from agora_serve import integrations, logging_setup, metrics, providers, runs_db, security


class DecideBody(BaseModel):
    request: DecisionRequest = Field(description="pregunta + estado")


class CompareBody(BaseModel):
    question: Any
    state: Any = None
    backends: list[str] | None = Field(
        default=None, max_length=10, description="nombres de backend; por defecto todos"
    )


class BackendConfig(BaseModel):
    """Alta de un backend en caliente (local o API). La clave vive solo en memoria."""

    name: str = Field(min_length=1, max_length=32, pattern="^[A-Za-z0-9][A-Za-z0-9_.-]*$")
    kind: str = "http"  # mock | http (compatible TypeSafe: LAYA local y JEV API)
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = Field(default=None, max_length=512)
    model: str | None = Field(default=None, max_length=128)

    @field_validator("base_url")
    @classmethod
    def _check_base_url(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        return security.validate_backend_url(str(v))


class PackBody(BaseModel):
    pack: str = Field(min_length=1, max_length=80)
    state: Any = None
    backends: list[str] | None = Field(default=None, max_length=10)


class ReplayBody(BaseModel):
    backend: str | None = Field(default=None, max_length=40)


class HostBody(BaseModel):
    """Autorizar un host de nube desde la consola (B-07)."""

    host: str = Field(min_length=3, max_length=120)
    confirm: bool = Field(default=False, description="true tras leer el aviso")


class StopBody(BaseModel):
    confirm: bool = Field(default=False, description="true para matar el proceso")


class FromTextBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000,
                      description="instruccion en lenguaje natural")
    type: str | None = Field(default=None, description="tipo preferido: choice | score | noul")


class ChatConfigBody(BaseModel):
    base_url: str | None = Field(default=None, min_length=4, max_length=500,
                                 description="http://127.0.0.1:8080 (base, sin /v1/chat/completions)")
    backend: str | None = Field(default=None, max_length=40,
                                description="nombre de un backend ya registrado (B-09)")
    model: str | None = Field(default=None, max_length=128)
    timeout: float | None = Field(default=None, ge=1, le=600)

    @field_validator("base_url")
    @classmethod
    def _url(cls, v: str) -> str:
        return security.validate_backend_url(v)


class StateFromTextBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000,
                      description="descripcion en lenguaje natural de lo que se quiere juzgar")


class AskBody(BaseModel):
    """Pregunta en lenguaje natural: el LLM la compila a JSON tipado y elige quien responde."""

    text: str = Field(min_length=1, max_length=4000)
    state: Any = None
    type: str | None = Field(default=None, description="tipo preferido: choice | score | noul")
    backends: list[str] | None = Field(default=None, max_length=10,
                                      description="backends candidatos; vacio = todos")
    mode: str = Field(default="auto", description="auto (elige uno) | all (comparar todos)")

    @field_validator("mode")
    @classmethod
    def _mode(cls, v: str) -> str:
        v = (v or "auto").strip().lower()
        if v not in ("auto", "all"):
            raise ValueError("mode debe ser 'auto' o 'all'")
        return v


class ReportBody(BaseModel):
    title: str | None = None
    state: Any = None
    pack: str | None = Field(default=None, description="nombre del pack a evaluar")
    questions: list[Any] | None = Field(default=None, max_length=50,
                                        description="preguntas sueltas")
    backends: list[str] | None = None


# Catalogo de modelos: sale de providers.py (B-01), ya no esta escrito a fuego.
# Se van el "LAYAA v2" mal escrito y el LLM de chat :8099 (muerto).
CATALOG = providers.catalogo_compat()


MAX_STATE_BYTES = 64_000
MAX_STORED_STATE_BYTES = 8_000

# Fichero de entorno del servidor LAYA local (su clave bearer). Se puede apuntar
# a otro sitio con AGORA_LAYA_ENV. Aqui no se escribe ningun valor: solo se lee.
LAYA_ENV_DEFAULT = str(Path.home() / "ai-netwatch" / "data" / "laya_serve.env")


def _env_key(name: str, base_url: str = "") -> str:
    """Clave de un backend cloud desde el entorno del usuario.

    Orden: <NOMBRE>_API_KEY, AGORA_API_KEY y, si el host es TypeSafe,
    TYPESAFE_API_KEY (la variable de entorno del usuario ya definida).
    """
    var = (name or "").upper().replace("-", "_").replace(".", "_") + "_API_KEY"
    for candidate in (var, "AGORA_API_KEY", "TYPESAFE_API_KEY"):
        value = os.environ.get(candidate, "").strip()
        if value:
            return value
    return ""


def _preset_clave_env(base_url: str) -> str:
    """Clave del preset cuyo host coincide con la base_url (B-04).

    Solo lee la variable de entorno nombrada; nunca escribe valores.
    """
    host = (urlsplit(base_url).netloc or "").lower()
    for p in providers.presets():
        if p["clave_env"] and (urlsplit(p["base_url"]).netloc or "").lower() == host:
            return os.environ.get(p["clave_env"], "").strip()
    return ""


def _local_key() -> str:
    """Clave de LAYA: env LAYA_API_KEY o el fichero de entorno del servidor local."""
    key = os.environ.get("LAYA_API_KEY", "").strip()
    if key:
        return key
    path = Path(os.environ.get("AGORA_LAYA_ENV", LAYA_ENV_DEFAULT))
    try:
        for linea in path.read_text(encoding="utf-8").splitlines():
            if linea.startswith("LAYA_API_KEY="):
                return linea.split("=", 1)[1].strip()
    except Exception:  # noqa: BLE001
        pass
    return ""


def _stored_state(state: Any) -> Any:
    """Estado que se guarda para replay: solo si es pequeno."""
    try:
        blob = json.dumps(state, ensure_ascii=False).encode("utf-8")
    except (TypeError, ValueError):
        return None
    return state if len(blob) <= MAX_STORED_STATE_BYTES else None


def _new_run_id() -> str:
    return uuid.uuid4().hex[:12]


def _check_state_size(state: Any) -> None:
    try:
        blob = json.dumps(state, ensure_ascii=False).encode("utf-8")
    except (TypeError, ValueError) as e:
        raise HTTPException(status_code=422, detail=f"state no serializable: {e}") from e
    if len(blob) > MAX_STATE_BYTES:
        raise HTTPException(status_code=413,
                            detail=f"state demasiado grande ({len(blob)} bytes; max {MAX_STATE_BYTES})")


def _degenerate_warning(decision: Any) -> str | None:
    """Distribucion uniforme = el modelo no tuvo datos para juzgar.

    No es un error: es una senal de que el `state` estaba vacio o era demasiado
    pobre. La UI lo muestra para que no se lea como un veredicto.
    """
    probs = list((getattr(decision, "probabilities", {}) or {}).values())
    if len(probs) < 2:
        return None
    if max(probs) - min(probs) <= 1e-6:
        return (f"distribucion uniforme sobre {len(probs)} criterios: el estado (state) "
                "esta vacio o no da datos para juzgar")
    return None


def _decision_event(backend: str, question: Any, decision: Any) -> dict:
    return {
        "backend": backend,
        "question_id": getattr(question, "id", None),
        "type": getattr(getattr(decision, "type", None), "value", None),
        "probabilities": dict(getattr(decision, "probabilities", {}) or {}),
        "expected": getattr(decision, "expected", None),
        "action": getattr(decision, "action", None),
        "latency_ms": getattr(getattr(decision, "trace", None), "latency_ms", None),
    }


def _save_run(item: dict) -> None:
    """Guarda una decision en el historial SQLite."""
    runs_db.insert(item)


# R-01: una sola fuente de versión para /health y FastAPI.
# Python 3.10 no tiene tomllib: la línea version se lee con una expresión regular.
def version_del_paquete() -> str:
    """Versión del paquete agora, o la declarada en pyproject.toml."""
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("agora")
    except PackageNotFoundError:
        pass
    try:
        texto = (Path(__file__).resolve().parent.parent / "pyproject.toml").read_text(encoding="utf-8")
    except OSError:
        return "0.0.0-dev"
    match = re.search(r'^version\s*=\s*"([^"]+)"', texto, re.MULTILINE)
    return match.group(1) if match else "0.0.0-dev"


def create_app() -> FastAPI:
    app = FastAPI(title="AGORA", version=version_del_paquete())
    security.install(app)
    logging_setup.setup_logging()
    app.state.log = logging_setup.get_logger()
    registry: dict[str, Any] = {"mock": MockAdapter()}
    from agora_serve import store

    # B-05: de donde viene la clave de cada backend. Nunca se guarda el valor.
    clave_origen: dict[str, dict[str, Any]] = {}

    def _origen_clave(name: str, cfg: dict, adapter: Any) -> dict[str, Any]:
        """Origen de la clave (entorno:<VAR> | fichero | ninguna) sin exponerla."""
        key = getattr(adapter, "api_key", "") or ""
        necesaria = adapter.info().privacy == "cloud"
        if not key:
            return {"origen": "ninguna", "necesaria": necesaria}
        base = str(cfg.get("base_url") or "")
        if "127.0.0.1" in base or "localhost" in base:
            var = "LAYA_API_KEY" if os.environ.get("LAYA_API_KEY", "").strip() else ""
            return {"origen": f"entorno:{var}" if var else "fichero",
                    "necesaria": necesaria}
        var = (name or "").upper().replace("-", "_").replace(".", "_") + "_API_KEY"
        for candidate in (var, "AGORA_API_KEY", "TYPESAFE_API_KEY"):
            if os.environ.get(candidate, "").strip():
                return {"origen": f"entorno:{candidate}", "necesaria": necesaria}
        host = (urlsplit(base).netloc or "").lower()
        for p in providers.presets():
            if p["clave_env"] and (urlsplit(p["base_url"]).netloc or "").lower() == host:
                if os.environ.get(p["clave_env"], "").strip():
                    return {"origen": f"entorno:{p['clave_env']}", "necesaria": necesaria}
        return {"origen": "fichero", "necesaria": necesaria}

    def build(cfg: dict) -> Any:
        """Crea un adaptador a partir de una config {name,kind,base_url,api_key,model}."""
        kind = str(cfg.get("kind") or "http").strip().lower()
        name = str(cfg.get("name") or "").strip().lower()
        if kind == "mock":
            adapter: Any = MockAdapter()
        elif kind == "chat":
            # Cualquier LLM local compatible con OpenAI (llama.cpp, Ollama, LM Studio,
            # Strata, vLLM) respondiendo preguntas tipadas.
            from agora_adapters.chat import ChatAdapter

            base = cfg.get("base_url") or "http://127.0.0.1:8080"
            es_local = "127.0.0.1" in base or "localhost" in base
            # B-04: un chat de nube busca la clave igual que la rama http:
            # entorno, luego la variable del preset por host, y al final la config.
            key = None if es_local else (_env_key(name, base) or _preset_clave_env(base)
                                        or cfg.get("api_key") or None)
            adapter = ChatAdapter(
                base_url=base,
                api_key=key,
                model=cfg.get("model") or None,
            )
            # Un chat apuntando a un host remoto es nube, aunque el adaptador
            # arrastre el defecto 'local' (B-04). No se toca si ya declara nube.
            if adapter.privacy == "local" and not es_local:
                adapter.privacy = "cloud"
                adapter.local = False
        else:
            # LAYA local y JEV API hablan la misma API compatible TypeSafe.
            from agora_adapters import LayaAdapter

            base = cfg.get("base_url") or "http://127.0.0.1:8787"
            es_local = "127.0.0.1" in base or "localhost" in base
            if es_local:
                key = cfg.get("api_key") or _local_key() or None
            else:
                # La clave de un backend cloud se busca PRIMERO en el entorno del usuario
                # (regla del vault: las claves no se escriben en ficheros).
                key = _env_key(name, base) or cfg.get("api_key") or None
            adapter = LayaAdapter(
                base_url=base,
                api_key=key,
                model=cfg.get("model") or None,
            )
        if name:
            adapter.name = name
        clave_origen[name] = _origen_clave(name, cfg, adapter)
        return adapter

    # 1) Backends persistidos (los que se configuraron en la UI).
    for cfg in store.load():
        nombre = str(cfg.get("name") or "").strip().lower()
        try:
            if not re.match(r"^[a-z0-9][a-z0-9_.-]{0,31}$", nombre):
                raise ValueError(f"nombre invalido: {nombre!r}")
            if cfg.get("base_url"):
                security.validate_backend_url(str(cfg["base_url"]))
            registry[nombre] = build(cfg)
        except Exception as e:  # noqa: BLE001
            app.state.log.warning("backend persistido descartado %s: %s", nombre or "?", e)

    # 2) Por entorno: LAYA local activo salvo AGORA_LAYAA=0 (si no esta ya persistido).
    if os.environ.get("AGORA_LAYAA", "1") != "0" and "laya" not in registry:
        try:
            registry["laya"] = build(
                {
                    "name": "laya",
                    "kind": "http",
                    "base_url": os.environ.get("AGORA_LAYAA_URL", "http://127.0.0.1:8787"),
                    "api_key": os.environ.get("LAYA_API_KEY") or None,
                }
            )
        except Exception:  # noqa: BLE001
            pass

    def register(name: str, adapter: Any) -> None:
        registry[name] = adapter

    app.state.registry = registry

    @app.get("/health")
    def health() -> dict:
        # R-01: la misma funcion que declara FastAPI; ya no hay dos cifras distintas.
        return {
            "ok": True,
            "service": "agora",
            "version": version_del_paquete(),
            "backends": list(registry),
        }

    @app.get("/catalog")
    def catalog() -> dict:
        from agora_serve import models as m

        out = []
        for c in CATALOG:
            st = m.status(c["name"])
            out.append({**c, **{k: st[k] for k in ("configurado", "starter", "probe", "up",
                                                    "lanzador")}})
        return {"catalog": out}

    @app.get("/v1/providers/presets")
    def providers_presets() -> dict:
        """Presets de proveedor, marcando los que ya estan registrados."""
        hosts = {urlsplit(registry[n].info().base_url or "").netloc for n in registry}
        out = []
        for p in providers.presets():
            host = urlsplit(p["base_url"]).netloc
            hay = bool(p["clave_env"]) and bool(os.environ.get(p["clave_env"], "").strip())
            out.append({**p, "registrado": bool(host) and host in hosts,
                        "clave_presente": hay})
        return {"count": len(out), "presets": out}

    @app.get("/v1/providers/detect")
    def providers_detect() -> dict:
        """Servidores locales vivos (loopback), marcando los ya registrados."""
        ya = {urlsplit(registry[n].info().base_url or "").netloc: n for n in registry}
        encontrados = providers.detectar_locales()
        for f in encontrados:
            host = urlsplit(f["base_url"]).netloc
            f["registrado"] = host in ya
            f["nombre_registrado"] = ya.get(host)
        return {"puertos": providers.puertos_por_defecto(), "detectados": encontrados}

    def _hosts_activos() -> list[dict[str, str]]:
        entorno = {h.strip().lower() for h in os.environ.get("AGORA_ALLOWED_API_HOSTS", "")
                   .split(",") if h.strip()}
        ui = security.hosts_ui()
        out = []
        for host in sorted(security.allowed_api_hosts()):
            origen = "ui" if host in ui else ("entorno" if host in entorno else "defecto")
            out.append({"host": host, "origen": origen})
        return out

    @app.get("/v1/providers/hosts")
    def providers_hosts() -> dict:
        """Hostes de nube permitidos y de donde vienen (defecto, entorno o UI)."""
        hosts = _hosts_activos()
        return {"count": len(hosts), "hosts": hosts}

    @app.post("/v1/providers/hosts")
    def providers_hosts_add(body: HostBody, request: Request) -> dict:
        """Autorizar un host de nube. Sin `confirm` no se hace nada (428)."""
        auth = request.headers.get("authorization", "")
        bearer = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if bearer and any(hmac.compare_digest(bearer, k) for k in security.api_keys()):
            raise HTTPException(status_code=403,
                                detail="la autorizacion de hosts se hace desde la consola, "
                                       "no con una clave de servicio")
        if not body.confirm:
            raise HTTPException(status_code=428,
                                detail="confirma el aviso: AGORA podria enviar estados a ese host")
        try:
            host = security.anadir_host_api(body.host)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        from agora_serve import models as m

        m._audit(f"autorizar host de nube {host} desde la consola")
        app.state.log.info("host de nube autorizado: %s", host)
        return {"ok": True, "host": host, "hosts": _hosts_activos()}

    @app.post("/models/{name}/start")
    def model_start(name: str) -> dict:
        from agora_serve import models as m

        try:
            return {"ok": True, **m.start(name.strip().lower())}
        except m.LanzadorError as e:
            raise HTTPException(status_code=409, detail=str(e)) from e
        except Exception as e:  # noqa: BLE001
            raise HTTPException(status_code=502, detail=str(e)) from e

    @app.get("/models/servidores-piloop")
    def models_piloop() -> dict:
        """Modelos del registro de Piloop, con VRAM y aviso de GPU compartida (B-08)."""
        from agora_serve import models as m

        return {"count": 0, "servidores": m.piloop_servidores()}

    @app.post("/models/{name}/stop")
    def model_stop(name: str, body: StopBody) -> dict:
        from agora_serve import models as m

        if not body.confirm:
            raise HTTPException(
                status_code=428,
                detail="confirmacion requerida: envia {\"confirm\": true}; se matara el proceso "
                       "que escuche en el puerto del modelo",
            )
        try:
            return {"ok": True, **m.stop(name.strip().lower())}
        except Exception as e:  # noqa: BLE001
            raise HTTPException(status_code=502, detail=str(e)) from e

    @app.get("/models/{name}/log")
    def model_log(name: str, lines: int = 40) -> dict:
        from agora_serve import models as m

        return m.tail(name.strip().lower(), max(1, min(500, lines)))

    @app.get("/backends")
    def backends() -> dict:
        out = []
        for n in registry:
            ficha = registry[n].info().model_dump()
            ficha["clave"] = clave_origen.get(n) or _origen_clave(n, {}, registry[n])
            out.append(ficha)
        return {"backends": out}

    @app.post("/backends")
    def add_backend(cfg: BackendConfig) -> dict:
        """Registra un backend en caliente y lo PERSISTE en el perfil del usuario."""
        name = cfg.name.strip().lower()
        if not name:
            raise HTTPException(status_code=422, detail="nombre requerido")
        kind = (cfg.kind or "http").strip().lower()
        if kind not in ("mock", "http", "typesafe", "laya", "jev", "chat"):
            raise HTTPException(status_code=422, detail=f"kind desconocido: {kind!r}")
        try:
            adapter = build(
                {
                    "name": name,
                    "kind": kind,
                    "base_url": cfg.base_url,
                    "api_key": cfg.api_key,
                    "model": cfg.model,
                }
            )
        except Exception as e:  # noqa: BLE001
            raise HTTPException(status_code=422, detail=f"no se pudo crear el backend: {e}") from e
        registry[name] = adapter
        store.upsert(
            {
                "name": name,
                "kind": kind if kind in ("mock", "chat") else "http",
                "base_url": cfg.base_url,
                "api_key": cfg.api_key,
                "model": cfg.model,
            }
        )
        info = adapter.info().model_dump()
        info["name"] = name
        return {"ok": True, "backend": info, "backends": list(registry), "persistido": True}

    @app.delete("/backends/{name}/key")
    def delete_backend_key(name: str) -> dict:
        name = name.strip().lower()
        if name not in registry:
            raise HTTPException(status_code=404, detail="backend no registrado")
        adapter = registry[name]
        if hasattr(adapter, "api_key"):
            adapter.api_key = ""
        store.remove_key(name)
        return {"ok": True, "backends": list(registry)}

    @app.post("/v1/backends/{name}/test")
    def test_backend(name: str) -> dict:
        """Prueba real: una decision minima. Devuelve el motivo exacto del fallo."""
        name = name.strip().lower()
        if name not in registry:
            raise HTTPException(status_code=404, detail="backend no registrado")
        q = Question(id="probe", type="choice", prompt="probe de conectividad",
                     criteria=["ok", "no"])
        t0 = time.monotonic()
        try:
            d = registry[name].decide(DecisionRequest(state={}, question=q, backend=name))
            return {"ok": True, "backend": name,
                    "latency_ms": round((time.monotonic() - t0) * 1000, 1),
                    "probabilities": dict(d.probabilities), "model": d.trace.model}
        except Exception as e:  # noqa: BLE001
            app.state.log.warning("test backend %s: %s", name, e)
            return {"ok": False, "backend": name, "error": str(e)}

    @app.delete("/backends/{name}")
    def del_backend(name: str) -> dict:
        name = name.strip().lower()
        if name == "mock":
            raise HTTPException(status_code=422, detail="mock no se puede quitar")
        if name not in registry:
            raise HTTPException(status_code=404, detail="backend no registrado")
        registry.pop(name, None)
        store.remove(name)
        return {"ok": True, "backends": list(registry)}

    @app.post("/v1/questions/from-text")
    def question_from_text(body: FromTextBody, request: Request) -> dict:
        """Convierte una instruccion en lenguaje natural en una pregunta tipada."""
        from agora_serve.questions import ChatError, chat_info, from_text

        _require_translator_consent(request)  # D-03
        try:
            q = from_text(body.text, default_type=body.type or "choice")
        except ChatError as e:
            raise HTTPException(status_code=502, detail=str(e)) from e
        return {"question": q.model_dump(), "generado_por": chat_info()}

    # ------------------------------------------------ LLM de chat (el traductor)
    @app.get("/v1/chat/config")
    def chat_config_get() -> dict:
        """Que LLM traduce el lenguaje natural a JSON tipado, y si esta vivo."""
        from agora_serve import chat_config

        cfg = chat_config.load()
        return {
            "config": cfg,
            "models": chat_config.list_models(cfg["base_url"]),
            "vivo": chat_config.probe(cfg["base_url"]),
            "detectados": chat_config.scan(),
        }

    @app.put("/v1/chat/config")
    def chat_config_put(body: ChatConfigBody) -> dict:
        """Configura el LLM de chat desde la UI (se persiste en ~/.agora/chat.json)."""
        from agora_serve import chat_config

        nombre = (body.backend or "").strip().lower()
        base = body.base_url
        privacidad = None
        if nombre:
            if nombre not in registry:
                raise HTTPException(status_code=404,
                                    detail=f"backend desconocido: {nombre!r}")
            ficha = registry[nombre].info()
            if ficha.kind != "chat":
                raise HTTPException(status_code=422,
                                    detail="el traductor debe ser un backend de chat "
                                           "(compatible con OpenAI)")
            base = ficha.base_url or base
            privacidad = ficha.privacy
        if not base:
            raise HTTPException(status_code=422, detail="hace falta base_url o un backend")
        try:
            cfg = chat_config.save(base, body.model, body.timeout,
                                   backend=nombre, privacidad=privacidad)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(status_code=422, detail=str(e)) from e
        app.state.log.info("chat config -> %s model=%s", cfg["url"], cfg["model"] or "(auto)")
        return {
            "ok": True,
            "config": cfg,
            "models": chat_config.list_models(cfg["base_url"]),
            "vivo": chat_config.probe(cfg["base_url"]),
        }

    @app.post("/v1/state/from-text")
    def state_from_text(body: StateFromTextBody, request: Request) -> dict:
        """Rellena el `state` a partir de una descripcion en lenguaje natural.

        El LLM traductor extrae los DATOS (comando, puerto, remitente, severidad...)
        y devuelve un objeto JSON. No decide nada: solo estructura el estado.
        """
        from agora_serve.questions import ChatError, chat_info, state_from_text

        _require_translator_consent(request)  # D-03
        try:
            state = state_from_text(body.text)
        except ChatError as e:
            raise HTTPException(status_code=502, detail=str(e)) from e
        _check_state_size(state)
        app.state.log.info("state from-text: %d claves", len(state))
        return {"state": state, "compiled_by": chat_info()}

    @app.get("/v1/chat/models")
    def chat_models(base_url: str | None = None) -> dict:
        from agora_serve import chat_config

        base = base_url or chat_config.load()["base_url"]
        return {"base_url": base, "models": chat_config.list_models(base),
                "vivo": chat_config.probe(base)}

    # ------------------------------------------------ preguntar en lenguaje natural
    @app.post("/v1/ask")
    def ask(body: AskBody, request: Request) -> dict:
        """Lenguaje natural -> pregunta tipada -> decision determinista.

        El LLM de chat compila la pregunta y sugiere quien responde; el codigo valida
        la sugerencia (backend existente + tipo soportado) y, si no vale, aplica un
        fallback determinista: local antes que cloud, mock al final.
        """
        from agora_serve.questions import ChatError, chat_info, compile_question

        _require_translator_consent(request)  # D-03: el traductor puede ser de nube
        _check_state_size(body.state)
        candidatos = [n for n in registry if n != "chat"]
        if body.backends:
            candidatos = [n.lower() for n in body.backends if n.lower() in registry]
            if not candidatos:
                raise HTTPException(status_code=422, detail="ningun backend candidato existe")
        fichas = [
            {"name": n, "kind": registry[n].info().kind,
             "privacy": registry[n].info().privacy,
             "supports": [t.value for t in registry[n].info().supports]}
            for n in candidatos
        ]
        try:
            question, routing = compile_question(body.text, default_type=body.type or "choice",
                                               backends=fichas)
        except ChatError as e:
            raise HTTPException(status_code=502, detail=f"no se pudo compilar la pregunta: {e}") from e

        soporta = {f["name"]: set(f["supports"]) for f in fichas}
        elegible = [n for n in candidatos if question.type.value in soporta[n]]
        if not elegible:
            raise HTTPException(status_code=422,
                                detail=f"ningun backend soporta el tipo {question.type.value}")
        # D2: la nube nunca se elige por enrutado automatico; hay que pedirla a mano.
        explicit = bool(body.backends)
        nubes = [n for n in elegible if registry[n].info().privacy == "cloud"]
        descartada_nube = False
        if not explicit and nubes:
            elegible = [n for n in elegible if n not in nubes]
            if not elegible:
                raise HTTPException(status_code=422,
                                    detail="no hay backends locales: la nube hay que elegirla a mano")
            descartada_nube = True
            if routing.get("backend") in nubes:
                routing = {"backend": None,
                           "motivo": "la nube solo se usa si se elige a mano",
                           "fuente": "codigo"}
        # C-02 / D-01 (lectura literal, decide Claude 2026-11-22): si se piden backends
        # de nube a mano, hay que consentirlos aunque la peticion no traiga estado, porque
        # a la nube sigue yendo la pregunta compilada del texto del usuario.
        if explicit and any(registry[n].info().privacy == "cloud" for n in elegible):
            _require_cloud_consent(request, elegible)
        # mock es determinista pero FALSO: solo se usa si no hay ningun modelo real.
        reales = [n for n in elegible if n != "mock"]
        sugerido = routing["backend"] if routing["backend"] in elegible else None
        if sugerido == "mock" and reales:
            sugerido = None
        elegido = sugerido
        if elegido is None:
            locales = [n for n in (reales or elegible) if registry[n].info().privacy == "local"]
            elegido = locales[0] if locales else (reales[0] if reales else elegible[-1])
            routing = {"backend": elegido,
                       "motivo": ("la nube solo se usa si se elige a mano" if descartada_nube
                                 else "fallback determinista (local primero)"),
                       "fuente": "codigo"}
        routing["candidatos"] = elegible

        state = body.state if body.state is not None else {}
        if body.mode == "all":
            decisiones = []
            for n in elegible:
                req = DecisionRequest(state=state, question=question, backend=n)
                t0 = time.monotonic()
                try:
                    d = registry[n].decide(req)
                    metrics.decision(n, True)
                    decisiones.append(d)
                    _save_run({
                        "id": _new_run_id(), "ts": time.time(), "backend": n,
                        "question_id": question.id, "question": question.model_dump(),
                        "state": _stored_state(state), "type": d.type.value,
                        "probabilities": dict(d.probabilities), "expected": d.expected,
                        "action": d.action,
                        "latency_ms": round((time.monotonic() - t0) * 1000.0, 3),
                    })
                except Exception as e:  # noqa: BLE001
                    metrics.decision(n, False)
                    decisiones.append(None)
                    app.state.log.warning("ask fallo backend=%s: %s", n, e)
            tops = [max(d.probabilities, key=d.probabilities.get) for d in decisiones if d]
            acuerdo = len(set(tops)) == 1 and len(tops) > 1
            integrations.emit("ask", {"backend": elegido, "question_id": question.id,
                                      "mode": "all", "backends": elegible})
            return {
                "question": question.model_dump(),
                "compiled_by": chat_info(),
                "routing": routing,
                "decisions": [d.model_dump() for d in decisiones if d],
                "avisos": {d.trace.backend: _degenerate_warning(d) for d in decisiones if d},
                "errors": {n: True for n, d in zip(elegible, decisiones) if d is None},
                "acuerdo_argmax": (tops[0] if acuerdo else None),
            }

        req = DecisionRequest(state=state, question=question, backend=elegido)
        t0 = time.monotonic()
        order = [elegido] + [n for n in elegible if n != elegido]
        decision = None
        errores = {}
        for n in order:
            try:
                decision = registry[n].decide(DecisionRequest(state=state, question=question, backend=n))
                metrics.decision(n, True)
                if n != elegido:
                    routing["backend"] = n
                    routing["motivo"] = f"{elegido} fallo; se uso {n}"
                    routing["fuente"] = "fallback"
                    elegido = n
                break
            except Exception as e:  # noqa: BLE001
                metrics.decision(n, False)
                errores[n] = str(e)
                app.state.log.warning("ask fallo backend=%s: %s", n, e)
        if decision is None:
            raise HTTPException(status_code=502,
                                detail=f"ningun backend pudo responder: {errores}")
        t0 = time.monotonic() - t0
        metrics.decision(elegido, True)
        app.state.log.info("ask backend=%s q=%s", elegido, question.id)
        integrations.emit("ask", _decision_event(elegido, question, decision))
        _save_run({
            "id": _new_run_id(), "ts": time.time(), "backend": elegido,
            "question_id": question.id, "question": question.model_dump(),
            "state": _stored_state(state), "type": decision.type.value,
            "probabilities": dict(decision.probabilities), "expected": decision.expected,
            "action": decision.action,
            "latency_ms": round((time.monotonic() - t0) * 1000.0, 3),
        })
        return {
            "question": question.model_dump(),
            "compiled_by": chat_info(),
            "routing": routing,
            "decision": decision.model_dump(),
            "errors": errores,
            "aviso": _degenerate_warning(decision),
        }

    def _resolve_questions(body: ReportBody) -> list[Question]:
        qs: list[Question] = []
        if body.questions:
            qs = [Question.model_validate(x) for x in body.questions]
        elif body.pack:
            from agora_serve.packs import list_packs

            p = next((x for x in list_packs() if x.name == body.pack), None)
            if p is None:
                raise HTTPException(status_code=404, detail=f"pack desconocido: {body.pack!r}")
            qs = [
                Question(id=q.id, type=q.type, prompt=q.prompt, criteria=q.criteria)
                for q in p.questions
            ]
        if not qs:
            raise HTTPException(status_code=422, detail="hace falta 'pack' o 'questions'")
        return qs

    @app.post("/v1/report/preview")
    def report_preview(body: ReportBody) -> dict:
        """Resumen de lo que incluiria el informe, sin generar el PDF."""
        qs = _resolve_questions(body)
        names = _resolve_backends(body.backends)
        names = [n for n in names if n in registry]
        if not names:
            raise HTTPException(status_code=422, detail="sin backends validos")
        return {
            "pack": body.pack,
            "question_count": len(qs),
            "backend_count": len(names),
            "backends": names,
            "questions": [{"id": q.id, "type": q.type.value, "prompt": q.prompt[:120]}
                          for q in qs[:20]],
            "title": body.title or "Informe de decisiones",
        }

    @app.post("/v1/report")
    def report(body: ReportBody, request: Request):
        """Informe PDF de un pack (o preguntas sueltas) sobre varios backends."""
        from datetime import datetime

        from fastapi.responses import Response

        from agora_serve.report import build_pdf

        qs = _resolve_questions(body)

        names = _resolve_backends(body.backends)
        names = [n for n in names if n in registry]
        if not names:
            raise HTTPException(status_code=422, detail="sin backends validos")
        _require_cloud_consent(request, names)

        state = body.state if body.state is not None else {}
        results = []
        for q in qs:
            by = []
            for n in names:
                req = DecisionRequest(state=state, question=q, backend=n)
                try:
                    d = registry[n].decide(req)
                    by.append({
                        "backend": n,
                        "model": d.trace.model,
                        "latency_ms": d.trace.latency_ms,
                        "probabilities": dict(d.probabilities),
                        "expected": d.expected,
                        "action": d.action,
                    })
                except Exception as e:  # noqa: BLE001
                    by.append({"backend": n, "error": str(e), "probabilities": {}})
            results.append({
                "question_id": q.id,
                "prompt": q.prompt,
                "type": q.type.value,
                "by_backend": by,
            })

        estado_txt = ""
        try:
            estado_txt = json.dumps(state, ensure_ascii=False)
        except Exception:
            estado_txt = str(state)
        if len(estado_txt) > 90:
            estado_txt = estado_txt[:87] + "..."

        pdf = build_pdf(
            title=body.title or "Informe de decisiones",
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
            results=results,
            backends=names,
            state_label=estado_txt,
        )
        base = body.pack or body.title or "informe"
        slug = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")[:40] or "informe"
        app.state.log.info("report pack=%s q=%d backends=%s", body.pack, len(qs), names)
        integrations.emit("report", {"pack": body.pack, "questions": len(qs), "backends": names})
        return Response(
            content=pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'inline; filename="agora-{slug}.pdf"'},
        )

    def _resolve_backends(pedidos: list[str] | None) -> list[str]:
        """Backends a usar. Sin lista explicita, solo locales (D2).

        D-02: los backends `chat` locales vuelven a contar por defecto. El chat que
        habia que excluir era el traductor del :8099, que ya no existe; un chat local
        (p. ej. qwen-local) es un decisor legitimo y un chat remoto cae fuera por ser
        nube (27df5ff).

        Con lista explicita, se conservan los pedidos que existen, en minusculas.
        """
        if not pedidos:
            return [n for n in registry if registry[n].info().privacy != "cloud"]
        return [n for n in (p.lower() for p in pedidos) if n in registry]

    def _require_cloud_consent(request: Request, names: list[str]) -> None:
        """D2: el estado no sale a la nube sin confirmacion de la sesion.

        Exento: quien llega con clave de servicio (una integracion que ya lo decidio).
        """
        if request.headers.get("X-AGORA-Cloud-OK", "").strip() == "1":
            return
        auth = request.headers.get("authorization", "")
        bearer = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if bearer and any(hmac.compare_digest(bearer, k) for k in security.api_keys()):
            return
        nubes = [n for n in names if registry[n].info().privacy == "cloud"]
        if nubes:
            host = urlsplit(registry[nubes[0]].info().base_url or "").netloc or "la nube"
            raise HTTPException(
                status_code=428,
                detail=f"el estado saldría a {host}; confirma el envio a la nube",
            )

    def _require_translator_consent(request: Request) -> None:
        """D-03: si quien traduce el lenguaje natural es de nube, el texto necesita consentimiento.

        Exento igual que D2: cabecera `X-AGORA-Cloud-OK: 1` o clave de servicio.
        La UI ya repite con la cabecera en /v1/ask (C-04); las dos rutas from-text
        quedan pendientes de la tanda de interfaz.
        """
        from agora_serve import chat_config

        cfg = chat_config.load()
        if (cfg.get("privacidad") or "local").lower() not in ("nube", "cloud"):
            return
        if request.headers.get("X-AGORA-Cloud-OK", "").strip() == "1":
            return
        auth = request.headers.get("authorization", "")
        bearer = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if bearer and any(hmac.compare_digest(bearer, k) for k in security.api_keys()):
            return
        host = urlsplit(cfg["url"] or "").netloc or "la nube"
        raise HTTPException(
            status_code=428,
            detail=f"el texto saldria a {host}; confirma el envio a la nube",
        )

    @app.post("/v1/decide", response_model=Decision)
    def decide(body: DecisionRequest, request: Request) -> Decision:
        _check_state_size(body.state)
        name = (body.backend or "mock").lower()
        if name not in registry:
            raise HTTPException(
                status_code=404,
                detail=f"backend desconocido {name!r}; disponibles: {sorted(registry)}",
            )
        _require_cloud_consent(request, [name])
        t0 = time.monotonic()
        try:
            decision = registry[name].decide(body)
        except Exception as e:  # noqa: BLE001
            metrics.decision(name, False)
            app.state.log.warning("decide fallo backend=%s: %s", name, e)
            raise HTTPException(status_code=502, detail=str(e)) from e
        metrics.decision(name, True)
        app.state.log.info("decide backend=%s q=%s", name, body.question.id)
        integrations.emit("decide", _decision_event(name, body.question, decision))
        _save_run({
            "id": _new_run_id(),
            "ts": time.time(),
            "backend": name,
            "question_id": body.question.id,
            "question": body.question.model_dump(),
            "state": _stored_state(body.state),
            "type": decision.type.value,
            "probabilities": dict(decision.probabilities),
            "expected": decision.expected,
            "action": decision.action,
            "latency_ms": round((time.monotonic() - t0) * 1000.0, 3),
        })
        return decision

    @app.post("/v1/decide/compare")
    def compare(body: CompareBody, request: Request) -> dict:
        _check_state_size(body.state)
        question = (
            Question.model_validate(body.question)
            if isinstance(body.question, dict)
            else body.question
        )
        names = _resolve_backends(body.backends)
        unknown = [n for n in (body.backends or []) if n.lower() not in registry]
        if unknown:
            raise HTTPException(
                status_code=404, detail=f"backends desconocidos: {unknown}"
            )
        _require_cloud_consent(request, names)
        results: dict[str, Decision] = {}
        errors: dict[str, str] = {}
        for name in names:
            req = DecisionRequest(
                state=body.state if body.state is not None else {},
                question=question,
                backend=name,
            )
            try:
                d = registry[name].decide(req)
            except Exception as e:  # noqa: BLE001
                errors[name] = str(e)
                continue
            results[name] = d
            _save_run({
                "id": _new_run_id(),
                "ts": time.time(),
                "backend": name,
                "question_id": question.id,
                "question": question.model_dump(),
                "state": _stored_state(body.state),
                "type": d.type.value,
                "probabilities": dict(d.probabilities),
                "expected": d.expected,
                "action": d.action,
                "latency_ms": 0.0,
            })
        metrics.compare(bool(results))
        app.state.log.info("compare backends=%s ok=%d err=%d", names, len(results), len(errors))
        integrations.emit("compare", {
            "question_id": question.id,
            "agreement": _agreement(results),
            "results": {n: _decision_event(n, question, d) for n, d in results.items()},
            "errors": errors,
        })
        if not results:
            raise HTTPException(status_code=502, detail={"errors": errors})
        return {
            "question_id": question.id,
            "results": results,
            "errors": errors,
            "agreement": _agreement(results),
        }

    @app.post("/v1/decide/pack")
    def decide_pack(body: PackBody, request: Request) -> dict:
        """Decisiones de todas las preguntas de un pack. Pensado para integraciones."""
        _check_state_size(body.state)
        qs = _resolve_questions(ReportBody(pack=body.pack, state=body.state))
        names = _resolve_backends(body.backends)
        names = [n for n in names if n in registry]
        if not names:
            raise HTTPException(status_code=422, detail="sin backends validos")
        _require_cloud_consent(request, names)
        state = body.state if body.state is not None else {}
        out = []
        errors: dict[str, str] = {}
        for q in qs:
            by = {}
            for n in names:
                req = DecisionRequest(state=state, question=q, backend=n)
                try:
                    d = registry[n].decide(req)
                except Exception as e:  # noqa: BLE001
                    errors[f"{q.id}/{n}"] = str(e)
                    by[n] = {"error": str(e)}
                    continue
                by[n] = _decision_event(n, q, d)
                _save_run({"id": _new_run_id(), "ts": time.time(), "backend": n,
                           "question_id": q.id, "question": q.model_dump(),
                           "state": _stored_state(state), "type": d.type.value,
                           "probabilities": dict(d.probabilities),
                           "expected": d.expected, "action": d.action,
                           "latency_ms": float(d.trace.latency_ms or 0.0)})
            out.append({"question_id": q.id, "prompt": q.prompt, "type": q.type.value,
                        "by_backend": by})
        metrics.pack()
        for q in out:
            for n, res in q["by_backend"].items():
                metrics.decision(n, "error" not in res)
        app.state.log.info("pack %s q=%d backends=%s", body.pack, len(qs), names)
        integrations.emit("decide", {"pack": body.pack, "questions": len(qs),
                                     "backends": names, "errors": errors})
        return {"pack": body.pack, "backends": names, "results": out, "errors": errors}

    @app.get("/metrics")
    def metrics_endpoint():
        """Metricas Prometheus (solo agregados, sin estado ni claves)."""
        from fastapi.responses import PlainTextResponse

        return PlainTextResponse(metrics.render(runs_db.count()),
                                 media_type="text/plain; version=0.0.4")

    @app.get("/v1/mcp")
    def mcp_info() -> dict:
        """Como conectar este AGORA como servidor MCP (stdio)."""
        import sys as _sys

        from agora_mcp.tools import TOOLS as MCP_TOOLS

        root = str(Path(__file__).resolve().parents[1])
        return {
            "transport": "stdio",
            "protocol": "2024-11-05",
            "command": _sys.executable,
            "args": ["-m", "agora_mcp"],
            "env": {"AGORA_URL": "http://127.0.0.1:8800", "PYTHONPATH": root},
            "tools": [{"name": t["name"], "description": t["description"]} for t in MCP_TOOLS],
        }

    @app.get("/v1/integrations")
    def integrations_status() -> dict:
        sinks = integrations.status()
        return {"sinks": sinks,
                "webhooks": [s for s in sinks if s.get("type") == "webhook"],
                "api_keys": len(security.api_keys())}

    @app.get("/v1/packs")
    def packs() -> dict:
        try:
            from .packs import list_packs  # F5
        except ImportError:
            return {"packs": []}

        return {"packs": [p.model_dump() for p in list_packs()]}

    @app.get("/v1/runs")
    def get_runs(limit: int = 50, offset: int = 0, backend: str | None = None) -> dict:
        total, items = runs_db.list_runs(limit=limit, offset=offset, backend=backend)
        return {"count": total, "runs": items}

    @app.delete("/v1/runs/{run_id}")
    def delete_run(run_id: str) -> dict:
        if not runs_db.delete(run_id):
            raise HTTPException(status_code=404, detail=f"run desconocido: {run_id}")
        app.state.log.info("run borrado %s", run_id)
        return {"ok": True, "deleted": run_id, "count": runs_db.count()}

    @app.delete("/v1/runs")
    def clear_runs() -> dict:
        n = runs_db.clear()
        app.state.log.warning("historial vaciado (%d runs)", n)
        return {"cleared": n}

    @app.post("/v1/runs/{run_id}/replay", response_model=Decision)
    def replay_run(run_id: str, body: ReplayBody, request: Request) -> Decision:
        """Repite una decision guardada con el backend original o el indicado."""
        row = runs_db.get(run_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"run desconocido: {run_id}")
        q = row.get("question")
        if not q:
            raise HTTPException(status_code=409,
                                detail="este run no guardo la pregunta (estado grande o version antigua)")
        name = (body.backend or row.get("backend") or "mock").lower()
        if name not in registry:
            raise HTTPException(status_code=404, detail=f"backend desconocido: {name}")
        _require_cloud_consent(request, [name])
        req = DecisionRequest(state=row.get("state") or {},
                              question=Question.model_validate(q), backend=name)
        try:
            d = registry[name].decide(req)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(status_code=502, detail=str(e)) from e
        _save_run({
            "id": _new_run_id(),
            "ts": time.time(),
            "backend": name,
            "question_id": req.question.id,
            "question": req.question.model_dump(),
            "state": _stored_state(req.state),
            "type": d.type.value,
            "probabilities": dict(d.probabilities),
            "expected": d.expected,
            "action": d.action,
            "latency_ms": round(float(d.trace.latency_ms or 0.0), 3),
            "replay_of": run_id,
        })
        metrics.decision(name, True)
        app.state.log.info("replay %s backend=%s", run_id, name)
        integrations.emit("replay", {"replay_of": run_id, **_decision_event(name, req.question, d)})
        return d

    @app.get("/v1/logs")
    def logs(lines: int = 80) -> dict:
        return {"lines": logging_setup.tail(max(1, min(500, lines)))}

    ui_dir = Path(__file__).resolve().parent.parent / "agora_ui"
    if ui_dir.is_dir():
        from fastapi.staticfiles import StaticFiles

        app.mount(
            "/ui",
            StaticFiles(directory=str(ui_dir), html=True),
            name="ui",
        )

    # Supervisor: relanza solo los modelos locales marcados 'autostart' (p. ej. LAYA) si se caen.
    import threading

    from agora_serve import models as _models

    threading.Thread(target=_models.supervisor_loop, args=(30.0,), daemon=True).start()

    return app


def _agreement(results: dict[str, Decision]) -> dict:
    """Acuerdo simple entre backends: argmax comun."""
    if len(results) < 2:
        return {"backends": list(results), "acuerdo_argmax": None}
    votes: dict[str, int] = {}
    for d in results.values():
        best = max(d.probabilities.values())
        for k, v in d.probabilities.items():
            if v == best:
                votes[k] = votes.get(k, 0) + 1
    top = sorted(k for k, c in votes.items() if c == len(results))
    return {"backends": list(results), "acuerdo_argmax": top or None}


app = create_app()


def main() -> None:
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8800)


if __name__ == "__main__":
    main()
