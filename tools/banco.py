#!/usr/bin/env python3
"""banco.py - banco de pruebas aislado de AGORA en el puerto 8821.

Sirve para probar sin tocar la consola diaria (:8800) ni la configuracion real
(C:\\Users\\...\\.agora). Arranca el servicio con un directorio de configuracion
temporal y sin claves de nube.

Uso:
    .venv\\Scripts\\python.exe tools\\banco.py arrancar
    .venv\\Scripts\\python.exe tools\\banco.py parar

Linea final: "BANCO OK http://127.0.0.1:8821/ui/" o "BANCO FALLO <motivo>".
Solo stdlib.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

HOST = "127.0.0.1"
PUERTO = 8821
CLAVES_AJENA = ("JEV_API_KEY", "TYPESAFE_API_KEY", "AGORA_API_KEY", "LAYA_API_KEY")
REPO = Path(__file__).resolve().parent.parent
STATE = Path(os.environ.get("TEMP") or tempfile.gettempdir()) / "agora-banco.json"
ESPERA_MAX = 30.0


def _health() -> bool:
    try:
        with urlopen(f"http://{HOST}:{PUERTO}/health", timeout=2) as r:
            return r.status == 200
    except (URLError, OSError):
        return False


def _port_libre() -> bool:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex((HOST, PUERTO)) != 0


def arrancar() -> int:
    if not _port_libre():
        print(f"BANCO FALLO el puerto {PUERTO} ya esta ocupado")
        return 1
    if STATE.exists():
        print(f"BANCO FALLO ya hay un banco registrado en {STATE}; paralo primero")
        return 1

    dir_temp = Path(tempfile.mkdtemp(prefix="agora-banco-"))
    env = os.environ.copy()
    env["AGORA_CONFIG_DIR"] = str(dir_temp)
    for clave in CLAVES_AJENA:
        env.pop(clave, None)

    try:
        proc = subprocess.Popen(
            [sys.executable, "-m", "agora.cli", "serve", "--host", HOST, "--port", str(PUERTO)],
            cwd=str(REPO),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as e:
        print(f"BANCO FALLO no se pudo lanzar el servicio: {e}")
        return 1

    limite = time.time() + ESPERA_MAX
    while time.time() < limite:
        if _health():
            STATE.write_text(
                json.dumps({"pid": proc.pid, "dir": str(dir_temp), "puerto": PUERTO}),
                encoding="utf-8",
            )
            print(f"BANCO OK http://{HOST}:{PUERTO}/ui/")
            return 0
        if proc.poll() is not None:
            print(f"BANCO FALLO el servicio termino con codigo {proc.returncode}")
            return 1
        time.sleep(0.5)

    subprocess.Popen(["taskkill", "/PID", str(proc.pid), "/F"])
    print(f"BANCO FALLO /health no respondio en {int(ESPERA_MAX)} s")
    return 1


def parar() -> int:
    if not STATE.exists():
        print("BANCO FALLO no hay banco arrancado")
        return 1
    try:
        data = json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"BANCO FALLO no se pudo leer {STATE}: {e}")
        return 1
    pid = data.get("pid")
    if not pid:
        print("BANCO FALLO el registro del banco no tiene pid")
        return 1
    r = subprocess.run(
        ["taskkill", "/PID", str(pid), "/F"],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    STATE.unlink(missing_ok=True)
    if r.returncode != 0:
        print(f"BANCO FALLO taskkill no pudo matar {pid}: {r.stderr.strip()}")
        return 1
    if _health():
        print(f"BANCO FALLO el banco sigue respondiendo tras matar {pid}")
        return 1
    print(f"BANCO OK parado pid {pid}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="banco", description="banco de pruebas de AGORA")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("arrancar", help="lanza el banco en 127.0.0.1:8821")
    sub.add_parser("parar", help="mata solo el proceso del banco")
    args = p.parse_args(argv)
    return arrancar() if args.cmd == "arrancar" else parar()


if __name__ == "__main__":
    raise SystemExit(main())
