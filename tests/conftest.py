"""Configuracion comun de tests.

- Desactiva el token de sesion (la bateria no lo necesita) y usa un directorio de
  configuracion temporal para no tocar `~/.agora` del usuario.
- `testserver` es el Host que usa TestClient.
- T-02: cada test tiene su PROPIO directorio de configuracion. Los backends y el
  traductor se persisten en AGORA_CONFIG_DIR; si un test deja un backend falso, el
  siguiente lo hereda y el resultado depende del orden de ejecucion. Aislando el
  directorio por test, el orden deja de importar.
"""
from __future__ import annotations

import os
import shutil
import tempfile

import pytest

os.environ.setdefault("AGORA_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1,::1")
os.environ.setdefault("AGORA_AUTH", "off")
os.environ.setdefault("AGORA_UI_TOKEN", "token-de-test")


@pytest.fixture(autouse=True)
def config_dir():
    """Directorio de configuracion nuevo para cada test, y vacío al terminar."""
    d = tempfile.mkdtemp(prefix="agora-test-")
    anterior = os.environ.get("AGORA_CONFIG_DIR")
    os.environ["AGORA_CONFIG_DIR"] = d
    try:
        yield d
    finally:
        if anterior:
            os.environ["AGORA_CONFIG_DIR"] = anterior
        else:
            os.environ.pop("AGORA_CONFIG_DIR", None)
        shutil.rmtree(d, ignore_errors=True)
