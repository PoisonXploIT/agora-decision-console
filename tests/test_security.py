"""Tests de la politica de red, auth local, limites y parada segura."""
from __future__ import annotations

import json
import os

import pytest
from fastapi.testclient import TestClient

from agora_adapters import chat
from agora_core.schemas import Question
from agora_serve import questions, security, store
from agora_serve.app import create_app


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app())


@pytest.fixture()
def chat_local(client, monkeypatch):
    """D-02: un chat local falso registrado, y retirado al terminar.

    La limpieza no es opcional (T-02): los backends se persisten en
    AGORA_CONFIG_DIR y, si quedan, el siguiente test los carga y sale a la red
    contra un puerto muerto. Sin ella, la suite dependia del orden.
    """
    class _ChatLocalFalso(chat.ChatAdapter):
        def _post(self, messages):
            return '{"probabilities": [0.6, 0.4]}'

    monkeypatch.setattr(chat, "ChatAdapter", _ChatLocalFalso)
    monkeypatch.setenv("AGORA_ALLOWED_API_HOSTS", "openrouter.ai")
    fichas = {}
    for nombre, base in (("chat-local-falso", "http://127.0.0.1:9997"),
                         ("chat-remoto", "https://openrouter.ai/api/v1")):
        r = client.post("/backends", json={"name": nombre, "kind": "chat",
                                           "base_url": base})
        assert r.status_code == 200
        fichas[nombre] = r.json()["backend"]
    try:
        yield fichas
    finally:
        for nombre in fichas:
            assert client.delete(f"/backends/{nombre}").status_code == 200
        # nada de estos dos sobrevive al test: ni en el registro ni en el fichero
        vivos = [b["name"] for b in client.get("/backends").json()["backends"]]
        persistidos = [b["name"] for b in store.load()]
        for nombre in fichas:
            assert nombre not in vivos
            assert nombre not in persistidos


class TestBackendUrlPolicy:
    def test_loopback_http_ok(self):
        for u in ("http://127.0.0.1:8787", "http://localhost:8901", "http://[::1]:9000"):
            assert security.validate_backend_url(u)

    def test_http_remoto_rechazado(self):
        for u in ("http://10.0.0.5:8787", "http://example.com", "http://169.254.169.254"):
            with pytest.raises(security.BadBackendUrl):
                security.validate_backend_url(u)

    def test_https_allowlist(self):
        assert security.validate_backend_url("https://api.typesafe.ai")

    def test_https_host_desconocido(self):
        for u in ("https://evil.example", "https://api.typesafe.ai.evil.tld"):
            with pytest.raises(security.BadBackendUrl):
                security.validate_backend_url(u)

    def test_credenciales_y_query(self):
        for u in ("http://user:pass@127.0.0.1:8787", "http://127.0.0.1:8787/x?y=1",
                  "http://127.0.0.1:8787#frag", "ftp://127.0.0.1:8787", ""):
            with pytest.raises(security.BadBackendUrl):
                security.validate_backend_url(u)


class TestApiGuards:
    def test_alta_backend_externo_rechazada(self, client: TestClient):
        r = client.post("/backends", json={"name": "malo", "kind": "http",
                                          "base_url": "http://10.0.0.5:8787"})
        assert r.status_code == 422

    def test_alta_backend_nombre_invalido(self, client: TestClient):
        r = client.post("/backends", json={"name": "../x", "kind": "http",
                                          "base_url": "http://127.0.0.1:8787"})
        assert r.status_code == 422

    def test_state_demasiado_grande(self, client: TestClient):
        big = {"x": "a" * 70_000}
        r = client.post("/v1/decide", json={
            "backend": "mock",
            "question": {"id": "q", "type": "choice", "prompt": "p", "criteria": ["a", "b"]},
            "state": big,
        })
        assert r.status_code == 413

    def test_texto_largo_rechazado(self, client: TestClient):
        r = client.post("/v1/questions/from-text", json={"text": "x" * 5000})
        assert r.status_code == 422

    def test_stop_sin_confirmacion(self, client: TestClient):
        r = client.post("/models/laya/stop", json={})
        assert r.status_code == 428

    def test_cabeceras_de_seguridad(self, client: TestClient):
        r = client.get("/ui/")
        assert r.status_code == 200
        assert "script-src 'self'" in r.headers["content-security-policy"]
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["cache-control"] == "no-store"

    def test_host_no_local_rechazado(self, client: TestClient):
        r = client.get("/health", headers={"host": "rebind.example"})
        assert r.status_code == 403


class TestToken:
    def test_token_obligatorio(self, client: TestClient):
        os.environ["AGORA_AUTH"] = "on"
        try:
            r = client.get("/v1/packs")
            assert r.status_code == 401
            r2 = client.get("/v1/packs", headers={"X-AGORA-Token": "token-de-test"})
            assert r2.status_code == 200
        finally:
            os.environ["AGORA_AUTH"] = "off"


_pregunta = {"id": "q", "type": "choice", "prompt": "decide", "criteria": ["a", "b"]}


class _NubeFalsa(chat.ChatAdapter):
    """Backend de nube FALSO: no llama a internet, responde una decision fija.

    Cuenta sus peticiones (`peticiones`) para probar que nunca se le llama.
    """

    privacy = "cloud"
    peticiones = 0

    def _post(self, messages):
        _NubeFalsa.peticiones += 1
        return '{"probabilities": [0.7, 0.3]}'


def _registrar_nube(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(chat, "ChatAdapter", _NubeFalsa)
    r = client.post("/backends", json={"name": "nube-falsa", "kind": "chat",
                                       "base_url": "http://127.0.0.1:9999"})
    assert r.status_code == 200


class TestConsentimientoNube:
    def test_decide_contra_nube_sin_cabecera_da_428(self, client: TestClient, monkeypatch):
        _registrar_nube(client, monkeypatch)
        r = client.post("/v1/decide", json={"backend": "nube-falsa", "question": _pregunta,
                                            "state": {"cmd": "id"}})
        assert r.status_code == 428
        assert "nube" in r.json()["detail"]

    def test_decide_contra_nube_con_cabecera_da_200(self, client: TestClient, monkeypatch):
        _registrar_nube(client, monkeypatch)
        r = client.post("/v1/decide", json={"backend": "nube-falsa", "question": _pregunta,
                                            "state": {"cmd": "id"}},
                        headers={"X-AGORA-Cloud-OK": "1"})
        assert r.status_code == 200
        assert r.json()["trace"]["privacy"] == "cloud"

    def test_decide_contra_nube_con_clave_de_servicio_da_200(self, client, monkeypatch):
        _registrar_nube(client, monkeypatch)
        monkeypatch.setenv("AGORA_API_KEYS", "clave-de-prueba")
        r = client.post("/v1/decide", json={"backend": "nube-falsa", "question": _pregunta,
                                            "state": {"cmd": "id"}},
                        headers={"Authorization": "Bearer clave-de-prueba"})
        assert r.status_code == 200

    def test_compare_contra_nube_sin_cabecera_da_428(self, client: TestClient, monkeypatch):
        _registrar_nube(client, monkeypatch)
        r = client.post("/v1/decide/compare", json={"question": _pregunta,
                                                    "backends": ["nube-falsa"]})
        assert r.status_code == 428

    def test_decide_local_no_pide_consentimiento(self, client: TestClient):
        r = client.post("/v1/decide", json={"backend": "mock", "question": _pregunta})
        assert r.status_code == 200


def _sugiere_nube(text, default_type="choice", backends=None):
    return Question(id="q", type="choice", prompt="decide", criteria=["a", "b"]), {
        "backend": "nube-falsa", "motivo": "el LLM propone la nube", "fuente": "llm"
    }


_PACK = "risk.safe_to_run"


class TestReglaUnicaDeNube:
    """C-03: ninguna ruta decide contra la nube sin consentimiento (D2)."""

    def test_pack_sin_backends_no_llama_a_la_nube(self, client, monkeypatch):
        _NubeFalsa.peticiones = 0
        _registrar_nube(client, monkeypatch)
        r = client.post("/v1/decide/pack", json={"pack": _PACK, "state": {"x": 1}})
        assert r.status_code == 200
        assert "nube-falsa" not in r.json()["backends"]
        assert _NubeFalsa.peticiones == 0

    def test_report_sin_backends_no_llama_a_la_nube(self, client, monkeypatch):
        _NubeFalsa.peticiones = 0
        _registrar_nube(client, monkeypatch)
        r = client.post("/v1/report", json={"pack": _PACK, "state": {"x": 1}})
        assert r.status_code == 200
        assert _NubeFalsa.peticiones == 0

    def test_compare_sin_backends_no_llama_a_la_nube(self, client, monkeypatch):
        _NubeFalsa.peticiones = 0
        _registrar_nube(client, monkeypatch)
        r = client.post("/v1/decide/compare", json={"question": _pregunta, "state": {"x": 1}})
        assert r.status_code == 200
        assert "nube-falsa" not in r.json()["results"]
        assert _NubeFalsa.peticiones == 0

    def test_pack_con_nube_sin_cabecera_da_428(self, client, monkeypatch):
        _NubeFalsa.peticiones = 0
        _registrar_nube(client, monkeypatch)
        r = client.post("/v1/decide/pack", json={"pack": _PACK, "state": {"x": 1},
                                                 "backends": ["nube-falsa"]})
        assert r.status_code == 428
        assert _NubeFalsa.peticiones == 0

    def test_report_con_nube_sin_cabecera_da_428(self, client, monkeypatch):
        _NubeFalsa.peticiones = 0
        _registrar_nube(client, monkeypatch)
        r = client.post("/v1/report", json={"pack": _PACK, "state": {"x": 1},
                                            "backends": ["nube-falsa"]})
        assert r.status_code == 428
        assert _NubeFalsa.peticiones == 0

    def test_replay_con_nube_sin_cabecera_da_428(self, client, monkeypatch):
        _NubeFalsa.peticiones = 0
        _registrar_nube(client, monkeypatch)
        client.post("/v1/decide", json={"backend": "mock", "question": _pregunta,
                                        "state": {"x": 1}})
        run_id = client.get("/v1/runs").json()["runs"][0]["id"]
        r = client.post(f"/v1/runs/{run_id}/replay", json={"backend": "nube-falsa"})
        assert r.status_code == 428
        assert _NubeFalsa.peticiones == 0

    def test_ask_con_nube_sin_cabecera_da_428(self, client, monkeypatch):
        _NubeFalsa.peticiones = 0
        _registrar_nube(client, monkeypatch)
        monkeypatch.setattr(questions, "compile_question", _sugiere_nube)
        r = client.post("/v1/ask", json={"text": "decide", "state": {"x": 1},
                                         "backends": ["nube-falsa"]})
        assert r.status_code == 428
        assert _NubeFalsa.peticiones == 0

    def test_pack_con_nube_con_cabecera_da_200(self, client, monkeypatch):
        _NubeFalsa.peticiones = 0
        _registrar_nube(client, monkeypatch)
        r = client.post("/v1/decide/pack", json={"pack": _PACK, "state": {"x": 1},
                                                 "backends": ["nube-falsa"]},
                        headers={"X-AGORA-Cloud-OK": "1"})
        assert r.status_code == 200
        assert _NubeFalsa.peticiones > 0

    def test_ask_con_nube_con_clave_de_servicio_da_200(self, client, monkeypatch):
        _NubeFalsa.peticiones = 0
        _registrar_nube(client, monkeypatch)
        monkeypatch.setattr(questions, "compile_question", _sugiere_nube)
        monkeypatch.setenv("AGORA_API_KEYS", "clave-de-prueba")
        r = client.post("/v1/ask", json={"text": "decide", "state": {"x": 1},
                                         "backends": ["nube-falsa"]},
                        headers={"Authorization": "Bearer clave-de-prueba"})
        assert r.status_code == 200
        assert _NubeFalsa.peticiones > 0


class TestChatLocalCuentaPorDefecto:
    """D-02: un chat local es un decisor valido; un chat remoto queda fuera por nube."""

    def test_pack_sin_backends_usa_el_chat_local_y_no_el_remoto(self, client, chat_local):
        assert chat_local["chat-local-falso"]["privacy"] == "local"
        assert chat_local["chat-remoto"]["privacy"] == "cloud"
        r = client.post("/v1/decide/pack", json={"pack": _PACK, "state": {"x": 1}})
        assert r.status_code == 200
        usados = r.json()["backends"]
        assert "chat-local-falso" in usados, "D-02: un chat local debe contar por defecto"
        assert "chat-remoto" not in usados, "un chat remoto es nube: no entra por defecto"

    def test_decide_puede_usar_un_chat_local_sin_backends_explicitos(self, client, chat_local):
        """D-02: `compare` sin backends incluye el chat local registrado."""
        r = client.post("/v1/decide/compare", json={"question": _pregunta, "state": {"x": 1}})
        assert r.status_code == 200
        assert "chat-local-falso" in r.json()["results"]


class TestClaveDeChatDesdeEntorno:
    """B-04: la rama 'chat' busca la clave igual que la rama 'http'."""

    def test_backend_chat_de_nube_toma_la_clave_del_entorno(self, client, monkeypatch):
        """B-04: la rama 'chat' busca la clave igual que la rama 'http'."""
        entorno = "clave-de-entorno-del-chat"
        pegada = "clave-pegada-en-la-config"
        for variable in ("AGORA_API_KEY", "TYPESAFE_API_KEY", "CHAT_NUBE_API_KEY"):
            monkeypatch.delenv(variable, raising=False)
        monkeypatch.setenv("OPENROUTER_API_KEY", entorno)
        monkeypatch.setenv("AGORA_ALLOWED_API_HOSTS", "openrouter.ai")
        r = client.post("/backends", json={"name": "chat-nube", "kind": "chat",
                                           "base_url": "https://openrouter.ai/api/v1",
                                           "api_key": pegada})
        assert r.status_code == 200
        adapter = client.app.state.registry["chat-nube"]
        assert adapter.api_key == entorno, "la env debe ir antes de la clave pegada"
        assert pegada not in client.get("/backends").text
        ficha = next(f for f in client.get("/backends").json()["backends"]
                     if f["name"] == "chat-nube")
        assert ficha["clave"] == {"origen": "entorno:OPENROUTER_API_KEY", "necesaria": True}


class TestClaveSinValor:
    """B-05: las respuestas dicen si hay clave, nunca cual es."""

    def test_el_valor_de_la_clave_no_aparece_en_nada(self, client, monkeypatch):
        secreto = "clave-de-prueba-no-visible-1234"
        host = "api." + "typesafe" + ".ai"
        monkeypatch.setenv("TYPESAFE_API_KEY", secreto)
        r = client.post("/backends", json={"name": "nube-prueba", "kind": "http",
                                           "base_url": "https://" + host})
        assert r.status_code == 200
        fichas = client.get("/backends").json()["backends"]
        ficha = next(f for f in fichas if f["name"] == "nube-prueba")
        assert ficha["clave"]["origen"] == "entorno:TYPESAFE_API_KEY"
        assert ficha["clave"]["necesaria"] is True
        for texto in (client.get("/backends").text,
                      client.get("/v1/providers/presets").text,
                      client.get("/catalog").text,
                      r.text):
            assert secreto not in texto

    def test_backend_sin_clave_lo_declara_como_ninguna(self, client):
        fichas = client.get("/backends").json()["backends"]
        mock = next(f for f in fichas if f["name"] == "mock")
        assert mock["clave"] == {"origen": "ninguna", "necesaria": False}

    def test_clave_guardada_en_el_perfil_se_declara_como_fichero(self, client, monkeypatch):
        # Sin ninguna variable de entorno que aplique, la clave pegada en el perfil
        # se declara como 'fichero' (B-05). Se borran las variables del entorno real
        # para que el test no dependa de lo que tenga lanzado el usuario.
        for variable in ("AGORA_API_KEY", "TYPESAFE_API_KEY", "NUBE_LOCAL_API_KEY",
                        "AGORA_API_KEYS"):
            monkeypatch.delenv(variable, raising=False)
        monkeypatch.setenv("AGORA_ALLOWED_API_HOSTS", "nube.local.test")
        valor = "clave-del-perfil-no-visible"
        client.post("/backends", json={"name": "nube-local", "kind": "http",
                                        "base_url": "https://nube.local.test",
                                        "api_key": valor})
        ficha = next(f for f in client.get("/backends").json()["backends"]
                     if f["name"] == "nube-local")
        assert ficha["clave"] == {"origen": "fichero", "necesaria": True}
        assert valor not in client.get("/backends").text

    def test_los_presets_dicen_si_su_clave_esta_presente_sin_valor(self, client, monkeypatch):
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
        presetos = client.get("/v1/providers/presets").json()["presets"]
        assert len(presetos) == 9
        or_ = next(p for p in presetos if p["id"] == "openrouter")
        assert or_["clave_env"] == "OPENROUTER_API_KEY" and or_["clave_presente"] is False
        monkeypatch.setenv("OPENROUTER_API_KEY", "valor-que-no-se-muestra")
        or_2 = next(p for p in client.get("/v1/providers/presets").json()["presets"]
                    if p["id"] == "openrouter")
        assert or_2["clave_presente"] is True
        assert "valor-que-no-se-muestra" not in client.get("/v1/providers/presets").text


class TestAllowlistDeNubeDesdeLaUI:
    """B-06 y B-07: la allowlist se puede ampliar desde la consola, con confirmacion."""

    def test_sin_confirmacion_no_se_autoriza_nada(self, client):
        r = client.post("/v1/providers/hosts", json={"host": "nube.ejemplo.test"})
        assert r.status_code == 428
        assert "nube.ejemplo.test" not in security.allowed_api_hosts()

    def test_confirmar_un_host_valido(self, client):
        r = client.post("/v1/providers/hosts",
                        json={"host": "nube.ejemplo.test", "confirm": True})
        assert r.status_code == 200
        assert "nube.ejemplo.test" in security.allowed_api_hosts()
        lista = client.get("/v1/providers/hosts").json()["hosts"]
        entry = next(h for h in lista if h["host"] == "nube.ejemplo.test")
        assert entry["origen"] == "ui"
        assert security.validate_backend_url("https://nube.ejemplo.test/v1")

    @pytest.mark.parametrize("host", [
        "127.0.0.1", "10.0.0.5", "localhost", "mi-host.local", "servidor.internal",
        "http://nube.ejemplo.test", "nube.ejemplo.test:443/r", "sinpunto", "..mal",
    ])
    def test_hosts_rechazados(self, client, host):
        r = client.post("/v1/providers/hosts", json={"host": host, "confirm": True})
        assert r.status_code == 422

    def test_clave_de_servicio_no_autoriza_hosts(self, client, monkeypatch):
        monkeypatch.setenv("AGORA_API_KEYS", "clave-de-servicio")
        r = client.post("/v1/providers/hosts",
                        json={"host": "otra.ejemplo.test", "confirm": True},
                        headers={"Authorization": "Bearer clave-de-servicio"})
        # El gate rechaza la clave de servicio en rutas de consola (401); la ruta
        # devolve 403 si llegara a entrar. Ninguno autoriza el host.
        assert r.status_code in (401, 403)
        assert "otra.ejemplo.test" not in security.allowed_api_hosts()

    def test_el_fichero_de_hosts_queda_en_el_perfil(self, client):
        client.post("/v1/providers/hosts",
                    json={"host": "permiso.ejemplo.test", "confirm": True})
        path = security.config_dir() / security.HOSTS_FILE
        assert path.exists()
        # Windows no aplica los permisos POSIX: el chmod(0o600) es un intento
        # (en Linux si se comprueba). Aqui solo se verifica el contenido.
        datos = json.loads(path.read_text(encoding="utf-8"))
        assert "permiso.ejemplo.test" in datos["hosts"]


class TestLanzadoresHonestos:
    """B-08: decir la verdad sobre el lanzador y avisar de la GPU compartida."""

    def test_arrancar_sin_lanzador_da_409(self, client):
        r = client.post("/models/no-existe/start", json={})
        assert r.status_code == 409
        assert "lanzador" in r.json()["detail"].lower()

    def test_estado_del_lanzador(self, tmp_path):
        from agora_serve import models

        assert models.lanzador_estado(None) == "sin_lanzador"
        assert models.lanzador_estado(str(tmp_path / "no-esta.bat")) == "no_encontrado"
        real = tmp_path / "si-esta.bat"
        real.write_text("@echo off", encoding="utf-8")
        assert models.lanzador_estado(str(real)) == "ok"

    def test_modelos_de_piloop_con_aviso_de_gpu(self, tmp_path, monkeypatch):
        from agora_serve import models

        registro = tmp_path / "modelos.json"
        registro.write_text(json.dumps({"modelos": [
            {"id": "qwen", "nombre": "Qwen 4B", "puerto": 8105, "vram_gb": 3.2,
             "vision": True, "auto_start": str(tmp_path / "arranca.bat"),
             "auto_stop": ["llama-server.exe"]},
            {"id": "otro", "nombre": "Otro", "puerto": 8106, "auto_start": "",
             "auto_stop": []},
        ]}), encoding="utf-8")
        monkeypatch.setenv("AGORA_PILOOP_MODELOS", str(registro))
        servidores = models.piloop_servidores()
        assert len(servidores) == 2
        primero = servidores[0]
        assert primero["vram_gb"] == 3.2 and primero["comparte_gpu"] is True
        assert primero["lanzador"] == "no_encontrado"
        assert servidores[1]["comparte_gpu"] is False
        assert servidores[1]["lanzador"] == "sin_lanzador"

    def test_catalog_devuelve_el_lanzador(self, client):
        """B-08b: /catalog no puede descartar el estado del lanzador."""
        entradas = client.get("/catalog").json()["catalog"]
        assert entradas
        for e in entradas:
            assert e["lanzador"] in ("ok", "no_encontrado", "sin_lanzador")
