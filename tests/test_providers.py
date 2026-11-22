"""Tests del catalogo de proveedores y la deteccion de servidores locales (B-02).

Ningun test llama a internet: la deteccion se hace contra el servidor falso
de tests/fakes/fake_openai_server.py, en loopback.
"""
from __future__ import annotations

import json
from pathlib import Path

from agora_serve import providers
from tests.fakes.fake_openai_server import FakeOpenAIServer

CAMPOS = {"id", "etiqueta", "familia", "kind", "base_url", "privacidad", "clave_env", "nota"}


def test_presets_tienen_todos_los_campos():
    presetos = providers.presets()
    assert presetos
    for p in presetos:
        assert set(p) >= CAMPOS, f"falta un campo en {p['id']}"
        assert p["familia"] in ("tipado", "chat")
        assert p["kind"] in ("http", "chat")
        assert p["privacidad"] in ("local", "nube")


def test_ids_de_preset_unicos():
    ids = [p["id"] for p in providers.presets()]
    assert len(ids) == len(set(ids))


def test_presets_locales_solo_loopback():
    for p in providers.presets():
        if p["privacidad"] == "local" and p["base_url"]:
            assert "127.0.0.1" in p["base_url"], f"{p['id']} se dice local pero no es loopback"


def test_presets_de_nube_solo_https_y_con_clave_env():
    for p in providers.presets():
        if p["privacidad"] == "nube":
            assert p["base_url"].startswith("https://"), f"{p['id']} de nube sin https"
            assert p["clave_env"], f"{p['id']} de nube sin variable de clave"


def test_catalogo_compat_mantiene_el_formato_antiguo():
    for c in providers.catalogo_compat():
        assert set(c) >= {"name", "label", "kind", "base_url", "needs_key", "privacy"}
        assert c["privacy"] in ("local", "cloud")
    labels = [c["label"] for c in providers.catalogo_compat()]
    assert not any("LAYAA" in label for label in labels)
    assert not any("8099" in label for label in labels)


def test_detectar_locales_encuentra_el_servidor_falso():
    server = FakeOpenAIServer().start()
    try:
        puerto = int(server.url.rsplit(":", 1)[1])
        encontrados = providers.detectar_locales([puerto])
        assert len(encontrados) == 1
        f = encontrados[0]
        assert f["base_url"] == server.url
        assert f["familia"] == "chat"
        assert "fake-chat-model" in f["modelos"]
        assert f["salud"] is True
    finally:
        server.stop()


def test_detectar_locales_no_inventa_nada():
    # Un puerto cerrado no aparece.
    assert providers.detectar_locales([59999]) == []


def test_puertos_por_defecto_incluyen_los_preset_locales():
    puertos = providers.puertos_por_defecto()
    assert {8787, 8080, 11434, 1234, 8000} <= set(puertos)
    assert all(1024 <= p <= 65535 for p in puertos)


def test_importar_piloop_con_json_de_juguete(tmp_path: Path):
    registro = {
        "modelos": [
            {
                "id": "qwen3.5-4b",
                "nombre": "Qwen3.5 4B",
                "model": "qwen3.5-4b-q6",
                "puerto": 8105,
                "vram_gb": 3.2,
                "vision": True,
                "auto_start": "C:\\arranca.bat",
                "auto_stop": ["llama-server.exe"],
            },
            {"id": "sin-puerto", "nombre": "no cuenta"},
        ]
    }
    ruta = tmp_path / "modelos.json"
    ruta.write_text(json.dumps(registro), encoding="utf-8")
    modelos = providers.importar_piloop(ruta)
    assert len(modelos) == 1
    m = modelos[0]
    assert m["id"] == "qwen3.5-4b" and m["puerto"] == 8105
    assert m["vram_gb"] == 3.2 and m["vision"] is True
    assert m["auto_stop"] == ["llama-server.exe"]


def test_importar_piloop_ruta_inexistente():
    assert providers.importar_piloop(Path("no-existe.json")) == []


def test_importar_piloop_no_ejecuta_nada(tmp_path: Path):
    ruta = tmp_path / "modelos.json"
    ruta.write_text(json.dumps({"modelos": [{"id": "x", "puerto": 9001,
                                            "auto_start": str(tmp_path / "no-existe.bat")}]}),
                    encoding="utf-8")
    modelos = providers.importar_piloop(ruta)
    assert modelos[0]["auto_start"].endswith("no-existe.bat")
    assert not list(tmp_path.glob("*.bat"))


def test_ruta_por_defecto_del_registro_de_piloop():
    p = providers.piloop_ruta()
    assert p and p.name == "modelos.json"
