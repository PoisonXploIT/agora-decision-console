"""Tests de la herramienta determinista de la fase 2 (A2-01).

Usa un JS de juguete con cuatro funciones: mover dos deja las otras dos en el
fichero original y el destino queda con las dos movidas, en orden.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tools.mover_funciones import mover

JS = """// --- util ---
function uno() {
  return 1;
}

function dos() {
  return 2;
}

// --- decide ---
const GLOBAL = 5;

async function tres(x) {
  return x + GLOBAL;
}

function cuatro() {
  return "cuatro";
}
"""


@pytest.fixture()
def ficheros(tmp_path):
    origen = tmp_path / "a.js"
    destino = tmp_path / "b.js"
    origen.write_text(JS, encoding="utf-8")
    destino.write_text("// destino\n", encoding="utf-8")
    return origen, destino


def test_mover_dos_deja_el_resto(ficheros):
    origen, destino = ficheros
    assert mover(origen, destino, ["uno", "tres"]) == 0
    movido = destino.read_text(encoding="utf-8")
    assert "function uno()" in movido and "async function tres(" in movido
    assert "function dos()" in origen.read_text(encoding="utf-8")
    assert "const GLOBAL = 5;" in origen.read_text(encoding="utf-8")
    assert "function cuatro()" in origen.read_text(encoding="utf-8")
    assert "function uno()" not in origen.read_text(encoding="utf-8")
    # el orden en el destino es el pedido
    assert movido.index("function uno()") < movido.index("async function tres(")


def test_no_dejar_colgado_el_const_siguiente(ficheros):
    origen, _ = ficheros
    mover(origen, ficheros[1], ["dos"])
    resto = origen.read_text(encoding="utf-8")
    assert "// --- decide ---" in resto and "const GLOBAL = 5;" in resto


def test_nombre_inexistente_no_escribe(ficheros):
    origen, destino = ficheros
    antes = origen.read_text(encoding="utf-8")
    assert mover(origen, destino, ["uno", "no-existe"]) == 1
    assert origen.read_text(encoding="utf-8") == antes
    assert destino.read_text(encoding="utf-8") == "// destino\n"


def test_node_check_de_los_dos(ficheros):
    origen, destino = ficheros
    mover(origen, destino, ["uno", "dos", "tres", "cuatro"])
    for f in (origen, destino):
        r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
