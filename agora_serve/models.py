"""models.py - arrancar y parar los servidores de modelo locales desde la UI.

Los lanzadores NO viven en el repo publico: se configuran en

    %USERPROFILE%\\.agora\\models.json     (o AGORA_CONFIG_DIR)

con esta forma:

    {
      "laya":     {"starter": "C:\\\\ruta\\\\laya-serve.bat",   "probe": "http://127.0.0.1:8787/health"},
      "otro":     {"starter": "C:\\\\ruta\\\\otro-serve.bat", "probe": "http://127.0.0.1:8901/health"}
    }

Solo se pueden lanzar lanzadores DECLARADOS aqui (nunca una ruta arbitraria
que venga de la peticion). El arranque abre una ventana de consola nueva para
ver los logs, como los servidores de llama.cpp.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any

from agora_serve import providers

CREATE_NEW_CONSOLE = 0x00000010


class LanzadorError(RuntimeError):
    """No se puede arrancar un modelo: el lanzador no esta (B-08)."""

# Modelos que el usuario ha parado a proposito: el supervisor no los relanza.
_PAUSED: set[str] = set()
# Ultimo intento de arranque por modelo, para no relanzar mientras esta cargando.
_LAST_START: dict[str, float] = {}
REINTENTO_MIN_S = 180.0


def _dir() -> Path:
    d = os.environ.get("AGORA_CONFIG_DIR")
    return Path(d) if d else (Path.home() / ".agora")


def config_path() -> Path:
    return _dir() / "models.json"


def local_models() -> dict[str, Any]:
    try:
        data = json.loads(config_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _probe(url: str, timeout: float = 2.5) -> bool | None:
    """El servidor esta VIVO si responde 200 con JSON.

    Antes bastaba con cualquier 200-499, y eso daba falso positivo: un buzon que
    redirige a su login dava 'arriba' cuando el modelo no estaba instalado. Un 302
    a una pagina HTML, un 404 o un texto plano ya no cuentan.
    """
    if not url:
        return None
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            code = getattr(r, "status", 200)
            if not (200 <= code < 400):
                return False
            cuerpo = r.read(2048)
            try:
                json.loads(cuerpo)
                return True
            except Exception:
                return False
    except Exception:
        return False


def _port(url: str) -> int | None:
    m = re.search(r":(\d{2,5})(?:/|$)", url or "")
    return int(m.group(1)) if m else None


def lanzador_estado(starter: str | None) -> str:
    """Que se puede hacer realmente con el lanzador de un modelo (B-08).

    ok            el fichero existe
    no_encontrado esta declarado pero el fichero no esta
    sin_lanzador  no hay nada configurado
    """
    if not starter:
        return "sin_lanzador"
    return "ok" if Path(starter).exists() else "no_encontrado"


def status(name: str) -> dict[str, Any]:
    cfg = local_models().get(name) or {}
    starter = cfg.get("starter")
    probe = cfg.get("probe")
    return {
        "name": name,
        "configurado": bool(starter),
        "lanzador": lanzador_estado(starter),
        "starter": starter,
        "probe": probe,
        "up": _probe(probe) if probe else None,
    }


def piloop_servidores() -> list[dict[str, Any]]:
    """Modelos de Piloop listados como servidores, con aviso de GPU compartida.

    `comparte_gpu` es True cuando su auto_start mata a llama-server: solo cabe
    uno en la GPU a la vez. Solo se lee el registro; no se arranca nada.
    """
    out = []
    for m in providers.importar_piloop():
        probe = f"http://127.0.0.1:{m['puerto']}/health"
        auto_stop = [str(s).lower() for s in m.get("auto_stop", [])]
        out.append({
            "name": m["id"],
            "label": m["nombre"] or m["id"],
            "puerto": m["puerto"],
            "base_url": f"http://127.0.0.1:{m['puerto']}",
            "familia": "chat",
            "vram_gb": m["vram_gb"],
            "vision": m["vision"],
            "comparte_gpu": any("llama-server" in s for s in auto_stop),
            "lanzador": lanzador_estado(m["auto_start"]),
            "starter": m["auto_start"],
            "probe": probe,
            "up": _probe(probe),
            "origen": "piloop",
        })
    return out


def start(name: str) -> dict[str, Any]:
    cfg = local_models().get(name) or {}
    starter = cfg.get("starter")
    estado = lanzador_estado(starter)
    if estado == "sin_lanzador":
        raise LanzadorError(
            f"{name!r} no tiene lanzador configurado en models.json"
        )
    if estado == "no_encontrado":
        raise LanzadorError(f"el lanzador declarado no existe: {starter}")
    _PAUSED.discard(name)
    if _probe(cfg.get("probe")):
        return {"name": name, "lanzado": False, "msg": "ya estaba levantado", "up": True}
    _lanzar(starter)
    _LAST_START[name] = time.time()
    _audit(f"start {name} -> {starter}")
    return {"name": name, "lanzado": True, "starter": starter, "msg": "ventana abierta; mira los logs"}


def _audit(msg: str) -> None:
    """Registro de acciones sensibles (arrancar, parar, matar)."""
    try:
        f = _dir() / "audit.log"
        f.parent.mkdir(parents=True, exist_ok=True)
        with open(f, "a", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
        try:
            f.chmod(0o600)
        except OSError:
            pass
    except Exception:
        pass


def _lanzar(starter: str) -> None:
    """Abre el .bat en su propia consola como proceso INDEPENDIENTE (como doble clic)."""
    try:
        os.startfile(starter)  # type: ignore[attr-defined]  (solo Windows)
    except Exception:  # noqa: BLE001
        subprocess.Popen(["cmd", "/c", starter], creationflags=CREATE_NEW_CONSOLE)


UI_PORT = 8800


def stop(name: str) -> dict[str, Any]:
    cfg = local_models().get(name) or {}
    _PAUSED.add(name)  # que el supervisor no lo relance
    port = _port(cfg.get("probe") or "")
    if not port:
        raise RuntimeError(f"sin puerto conocido para {name!r} (models.json: probe)")
    if port == UI_PORT:
        raise RuntimeError("el probe apunta al puerto de la propia consola (8800); abortado")
    if not (1024 <= port <= 65535):
        raise RuntimeError(f"puerto fuera de rango: {port}")
    try:
        res = subprocess.run(["netstat", "-ano"], capture_output=True, timeout=20)
        out = (res.stdout or b"").decode("cp850", "replace")
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"no se pudo consultar netstat: {e}") from e
    pids: set[str] = set()
    for line in out.splitlines():
        if f":{port} " in line and "LISTENING" in line.upper():
            parts = line.split()
            if parts:
                pids.add(parts[-1])
    propio = str(os.getpid())
    pids.discard(propio)
    pids.discard("0")
    pids.discard("4")
    if not pids:
        _audit(f"stop {name} puerto {port}: nada que parar")
        return {"name": name, "puerto": port, "parados": [],
                "msg": "nada escuchando en el puerto (o era este proceso)"}
    parados = []
    for pid in sorted(pids):
        r = subprocess.run(["taskkill", "/F", "/T", "/PID", pid],
                           capture_output=True, text=True)
        if r.returncode == 0:
            parados.append(pid)
    _audit(f"stop {name} puerto {port}: pids {sorted(pids)} parados {parados}")
    return {"name": name, "puerto": port, "parados": parados,
            "msg": f"{len(parados)} proceso(s) terminados"}


# ------------------------------------------------------------------ supervisor

def _sup_log(msg: str) -> None:
    try:
        f = _dir() / "supervisor.log"
        f.parent.mkdir(parents=True, exist_ok=True)
        with open(f, "a", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except Exception:
        pass


def supervisor_tick() -> list[str]:
    """Relanza los modelos marcados 'autostart' que esten caidos (salvo parada manual)."""
    relanzados = []
    for name, cfg in local_models().items():
        if not cfg.get("autostart") or name in _PAUSED:
            continue
        starter, probe = cfg.get("starter"), cfg.get("probe")
        if not starter or not probe or not Path(starter).exists():
            continue
        if _probe(probe):
            continue
        # No relanzar si acaba de intentarlo (el modelo tarda en cargar y la sonda aun falla).
        if time.time() - _LAST_START.get(name, 0) < REINTENTO_MIN_S:
            continue
        _sup_log(f"autostart: {name} estaba caido; lo relanzo")
        _lanzar(starter)
        _LAST_START[name] = time.time()
        relanzados.append(name)
    return relanzados


def supervisor_loop(interval: float = 30.0) -> None:
    while True:
        try:
            supervisor_tick()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(interval)


def tail(name: str, lines: int = 40) -> dict[str, Any]:
    """Ultimas lineas del log del modelo (si esta configurado)."""
    cfg = local_models().get(name) or {}
    log = cfg.get("log")
    if not log or not Path(log).exists():
        return {"name": name, "log": None, "lineas": []}
    try:
        contenido = Path(log).read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception as e:  # noqa: BLE001
        return {"name": name, "log": log, "lineas": [f"(no se pudo leer: {e})"]}
    return {"name": name, "log": log, "lineas": contenido[-lines:]}
