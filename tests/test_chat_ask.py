"""Tests del LLM de chat configurable y del flujo /v1/ask (lenguaje natural -> tipado).

Cubre dos cosas nuevas:

- ChatAdapter: cualquier LLM local compatible con OpenAI responde una pregunta
  tipada y su salida se normaliza a probabilidades canonicas.
- /v1/ask: el chat compila la pregunta y propone un backend; el codigo valida la
  propuesta y cae a un fallback determinista si no vale.
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from agora_adapters import chat
from agora_adapters.chat import AdapterError, ChatAdapter, completions_url, models_url
from agora_core.schemas import DecisionRequest, Question
from agora_serve import chat_config, questions
from agora_serve.app import create_app


@pytest.fixture()
def client():
    c = TestClient(create_app())
    c.delete("/v1/runs")          # no contaminar el historial compartido
    yield c
    c.delete("/v1/runs")


# ------------------------------------------------------------ URLs

def test_completions_url_normaliza():
    assert completions_url("http://127.0.0.1:8080") == "http://127.0.0.1:8080/v1/chat/completions"
    assert completions_url("http://127.0.0.1:8080/v1") == "http://127.0.0.1:8080/v1/chat/completions"
    assert models_url("http://127.0.0.1:8080/v1/chat/completions") == "http://127.0.0.1:8080/v1/models"


# ------------------------------------------------------------ ChatAdapter

class _FakeChat(ChatAdapter):
    """ChatAdapter con la red sustituida por una respuesta fija."""

    def __init__(self, respuesta: str):
        super().__init__(base_url="http://127.0.0.1:9999", model="fake-1")
        self._respuesta = respuesta

    def _post(self, messages):
        return self._respuesta

    def _model_name(self):
        return "fake-1"


def _pregunta():
    return Question(id="q1", type="choice", prompt="decide", criteria=["zeta", "alpha", "mida"])


def test_chat_adapter_lista_posicional():
    ad = _FakeChat('{"probabilities": [0.5, 0.25, 0.25]}')
    d = ad.decide(DecisionRequest(state={"x": 1}, question=_pregunta(), backend="fake"))
    assert list(d.probabilities) == ["zeta", "alpha", "mida"]
    assert abs(sum(d.probabilities.values()) - 1.0) < 1e-9
    assert d.trace.criteria_order == ["zeta", "alpha", "mida"]


def test_chat_adapter_dict_por_nombre_reordena():
    ad = _FakeChat('{"alpha": 1, "zeta": 3, "mida": 0}')
    d = ad.decide(DecisionRequest(state={}, question=_pregunta(), backend="fake"))
    assert list(d.probabilities) == ["zeta", "alpha", "mida"]
    assert d.probabilities["zeta"] == 0.75


def test_chat_adapter_prosa_fallback():
    ad = _FakeChat("yo diria 0.6, 0.3, 0.1 mas o menos")
    d = ad.decide(DecisionRequest(state={}, question=_pregunta(), backend="fake"))
    assert d.probabilities["zeta"] == 0.6


def test_chat_adapter_incompatible_rompe_el_contrato():
    ad = _FakeChat("no se")
    with pytest.raises(AdapterError):
        ad.decide(DecisionRequest(state={}, question=_pregunta(), backend="fake"))


def test_chat_adapter_noul_devuelve_accion():
    q = Question(id="n1", type="noul", prompt="que hago", criteria=["aislar", "ignorar"])
    ad = _FakeChat('{"probabilities": [0.8, 0.2]}')
    d = ad.decide(DecisionRequest(state={}, question=q, backend="fake"))
    assert d.action == "aislar" and d.text


# ------------------------------------------------------------ config del traductor

def test_chat_config_guardado_desde_la_ui(client):
    r = client.put("/v1/chat/config", json={"base_url": "http://127.0.0.1:8080/v1",
                                            "model": "mini", "timeout": 60})
    assert r.status_code == 200
    cfg = client.get("/v1/chat/config").json()["config"]
    assert cfg["base_url"] == "http://127.0.0.1:8080"
    assert cfg["model"] == "mini"
    assert cfg["url"] == "http://127.0.0.1:8080/v1/chat/completions"


def test_chat_config_rechaza_url_rara(client):
    r = client.put("/v1/chat/config", json={"base_url": "ftp://127.0.0.1:1"})
    assert r.status_code == 422


def test_questions_usan_la_config(client):
    chat_config.save("http://127.0.0.1:8080", "mini")
    assert questions._chat_url() == "http://127.0.0.1:8080/v1/chat/completions"
    assert questions._model() == "mini"


# ------------------------------------------------------------ /v1/ask

def test_ask_routing_llm_validado(client, monkeypatch):
    monkeypatch.setattr(
        questions,
        "compile_question",
        lambda text, default_type="choice", backends=None: (
            Question(id="q", type="choice", prompt="decide", criteria=["a", "b"]),
            {"backend": "mock", "motivo": "prueba", "fuente": "llm"},
        ),
    )
    r = client.post("/v1/ask", json={"text": "decide algo", "state": {"x": 1}})
    assert r.status_code == 200
    body = r.json()
    assert body["question"]["criteria"] == ["a", "b"]
    assert body["decision"]["probabilities"]
    assert "mock" in body["routing"]["candidatos"]


def test_ask_sugerencia_inexistente_usa_fallback(client, monkeypatch):
    monkeypatch.setattr(
        questions,
        "compile_question",
        lambda text, default_type="choice", backends=None: (
            Question(id="q", type="choice", prompt="decide", criteria=["a", "b"]),
            {"backend": "no-existe", "motivo": "el modelo se colo", "fuente": "llm"},
        ),
    )
    body = client.post("/v1/ask", json={"text": "decide"}).json()
    assert body["routing"]["fuente"] in ("codigo", "fallback")
    assert body["routing"]["backend"] in body["routing"]["candidatos"]


def test_ask_mode_all_compara(client, monkeypatch):
    monkeypatch.setattr(
        questions,
        "compile_question",
        lambda text, default_type="choice", backends=None: (
            Question(id="q", type="score", prompt="nivel", criteria=["bajo", "alto"]),
            {"backend": "mock", "motivo": "prueba", "fuente": "llm"},
        ),
    )
    body = client.post("/v1/ask", json={"text": "nivel de riesgo", "mode": "all"}).json()
    assert len(body["decisions"]) >= 1
    for d in body["decisions"]:
        assert list(d["probabilities"]) == ["bajo", "alto"]
        assert d["expected"] is not None


def test_ask_no_acepta_mode_raro(client):
    r = client.post("/v1/ask", json={"text": "hola", "mode": "todo"})
    assert r.status_code == 422


# ------------------------------------------------------------ privacidad: la nube no se cuela

class _NubeFalsa(ChatAdapter):
    """Backend de nube FALSO: no llama a internet, solo cuenta sus peticiones."""

    privacy = "cloud"
    peticiones = 0

    def __init__(self, base_url="http://127.0.0.1:9999", model=None, api_key=None):
        super().__init__(base_url=base_url, model=model, api_key=api_key)

    def _post(self, messages):
        _NubeFalsa.peticiones += 1
        return '{"probabilities": [0.6, 0.3, 0.1]}'


def _sugiere_nube(backend):
    return lambda text, default_type="choice", backends=None: (
        Question(id="q", type="choice", prompt="decide", criteria=["a", "b", "c"]),
        {"backend": backend, "motivo": "el LLM propone la nube", "fuente": "llm"},
    )


@pytest.fixture()
def client_sin_laya(monkeypatch):
    """Client sin el backend LAYA del catalogo: solo queda mock + lo que se registre."""
    monkeypatch.setenv("AGORA_LAYAA", "0")
    c = TestClient(create_app())
    c.delete("/v1/runs")
    yield c
    c.delete("/v1/runs")


def test_ask_sin_backends_no_toca_la_nube(client_sin_laya, monkeypatch):
    _NubeFalsa.peticiones = 0
    monkeypatch.setattr(chat, "ChatAdapter", _NubeFalsa)
    client_sin_laya.post("/backends", json={"name": "nube-falsa", "kind": "chat",
                                            "base_url": "http://127.0.0.1:9999"})
    monkeypatch.setattr(questions, "compile_question", _sugiere_nube("nube-falsa"))
    body = client_sin_laya.post("/v1/ask", json={"text": "decide algo"}).json()
    assert body["routing"]["backend"] != "nube-falsa"
    assert body["decision"]["trace"]["backend"] == "mock"
    assert _NubeFalsa.peticiones == 0
    assert "nube" in body["routing"]["motivo"]


def test_ask_con_nube_explicita_y_consentimiento_usa_la_nube(client_sin_laya, monkeypatch):
    _NubeFalsa.peticiones = 0
    monkeypatch.setattr(chat, "ChatAdapter", _NubeFalsa)
    client_sin_laya.post("/backends", json={"name": "nube-falsa", "kind": "chat",
                                            "base_url": "http://127.0.0.1:9999"})
    monkeypatch.setattr(questions, "compile_question", _sugiere_nube("nube-falsa"))
    body = client_sin_laya.post("/v1/ask", json={"text": "decide",
                                         "backends": ["nube-falsa"]},
                                         headers={"X-AGORA-Cloud-OK": "1"}).json()
    assert body["routing"]["backend"] == "nube-falsa"
    assert _NubeFalsa.peticiones == 1


def test_ask_con_nube_explicita_sin_consentimiento_y_sin_estado_da_428(client_sin_laya, monkeypatch):
    """D-01: la nube explicita se consiente siempre, no solo cuando hay estado."""
    _NubeFalsa.peticiones = 0
    monkeypatch.setattr(chat, "ChatAdapter", _NubeFalsa)
    client_sin_laya.post("/backends", json={"name": "nube-falsa", "kind": "chat",
                                            "base_url": "http://127.0.0.1:9999"})
    monkeypatch.setattr(questions, "compile_question", _sugiere_nube("nube-falsa"))
    r = client_sin_laya.post("/v1/ask", json={"text": "decide",
                                            "backends": ["nube-falsa"]})
    assert r.status_code == 428
    assert "nube" in r.json()["detail"]
    assert _NubeFalsa.peticiones == 0


# -------------------------------------------------- D-04: traductor por backend y su consentimiento

class _TraductorSinRed:
    """Sustituye urllib.request.urlopen: no sale a la red y apunta quien llama.

    `rec` es un dict con peticiones y autorizacion para comprobar la clave (D-04c).
    """

    def __init__(self, rec: dict):
        self.rec = rec

    def __call__(self, req, timeout=None):
        self.rec["peticiones"] += 1
        self.rec["autorizacion"] = req.get_header("Authorization")
        contenido = '{"cmd": "ls", "severity": "baja"}'
        payload = json.dumps({"choices": [{"message": {"content": contenido}}]}).encode()

        class Resp:
            status = 200

            def read(self):
                return payload

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        return Resp()


def _traductor_de_nube(client, monkeypatch) -> dict:
    """Registra un chat de host remoto y lo pone como traductor. Devuelve el registro."""
    secreto = "clave-de-prueba-del-traductor-5678"
    host = "nube-local" + ".test"
    rec = {"peticiones": 0, "autorizacion": None}
    monkeypatch.setenv("AGORA_ALLOWED_API_HOSTS", host)
    monkeypatch.setenv("AGORA_CHAT_KEY", secreto)
    monkeypatch.setattr(questions.urllib.request, "urlopen", _TraductorSinRed(rec))
    monkeypatch.setattr(chat_config, "probe", lambda base_url=None, timeout=4.0: True)
    monkeypatch.setattr(chat_config, "list_models", lambda base_url=None, timeout=8.0: [])
    r = client.post("/backends", json={"name": "traductor-nube", "kind": "chat",
                                       "base_url": "https://" + host + "/api"})
    assert r.status_code == 200
    assert r.json()["backend"]["privacy"] == "cloud"
    r = client.put("/v1/chat/config", json={"backend": "traductor-nube",
                                            "model": "modelo-falso"})
    assert r.status_code == 200
    return {"secreto": secreto, "rec": rec}


def test_traductor_por_backend_local_registrado(client):
    """D-04a: PUT /v1/chat/config con un chat local registrado; GET lo devuelve local."""
    r = client.post("/backends", json={"name": "chat-local-d04", "kind": "chat",
                                       "base_url": "http://127.0.0.1:9995"})
    assert r.status_code == 200
    r = client.put("/v1/chat/config", json={"backend": "chat-local-d04", "model": "mini"})
    assert r.status_code == 200
    cfg = client.get("/v1/chat/config").json()["config"]
    assert cfg["backend"] == "chat-local-d04"
    assert cfg["privacidad"] == "local"
    assert cfg["base_url"] == "http://127.0.0.1:9995"


def test_traductor_por_backend_que_no_es_chat_da_422(client):
    r = client.put("/v1/chat/config", json={"backend": "mock"})
    assert r.status_code == 422
    assert "chat" in r.json()["detail"]


def test_traductor_por_backend_inexistente_da_404(client):
    r = client.put("/v1/chat/config", json={"backend": "no-existe-d04"})
    assert r.status_code == 404


def test_traductor_de_nube_sin_consentimiento_da_428(client, monkeypatch):
    """D-03 y D-04c: el texto del usuario no sale a la nube sin confirmar."""
    d = _traductor_de_nube(client, monkeypatch)
    r = client.post("/v1/state/from-text", json={"text": "un comando bash"})
    assert r.status_code == 428
    assert "texto" in r.json()["detail"] and "nube" in r.json()["detail"]
    assert d["rec"]["peticiones"] == 0
    r2 = client.post("/v1/questions/from-text", json={"text": "clasifica un comando"})
    assert r2.status_code == 428
    assert d["rec"]["peticiones"] == 0


def test_traductor_de_nube_con_consentimiento_envia_la_clave(client, monkeypatch):
    """D-04c: con la cabecera, el traductor de nube recibe su clave del entorno."""
    d = _traductor_de_nube(client, monkeypatch)
    r = client.post("/v1/state/from-text", json={"text": "un comando bash"},
                    headers={"X-AGORA-Cloud-OK": "1"})
    assert r.status_code == 200
    assert d["rec"]["peticiones"] >= 1
    assert d["rec"]["autorizacion"] == "Bearer " + d["secreto"]


def test_la_clave_del_traductor_no_aparece_en_el_config(client, monkeypatch):
    """D-04d: GET /v1/chat/config dice si hay clave, nunca cual es."""
    d = _traductor_de_nube(client, monkeypatch)
    texto = client.get("/v1/chat/config").text
    assert d["secreto"] not in texto


# ---------------------------------- T-03: quien traduce cuando no hay chat.json

def _escaneo_controlado(monkeypatch, vivos):
    """Sin chat.json ni env: el escaneo lo decide la prueba, no la red."""
    monkeypatch.delenv("AGORA_CHAT_URL", raising=False)
    monkeypatch.delenv("AGORA_CHAT_MODEL", raising=False)
    monkeypatch.setattr(chat_config, "_BASE_DEFECTO", {})
    monkeypatch.setattr(chat_config, "scan", lambda: vivos)


def test_sin_chat_json_y_sin_chat_vivo_no_hay_traductor(monkeypatch):
    _escaneo_controlado(monkeypatch, [])
    cfg = chat_config.load()
    assert cfg["disponible"] is False
    assert cfg["base_url"] == ""
    assert cfg["url"] == ""


def test_el_defecto_es_el_primer_chat_local_vivo(monkeypatch):
    _escaneo_controlado(monkeypatch, [
        {"label": "llama.cpp", "base_url": "http://127.0.0.1:8080", "models": ["mini"]},
        {"label": "Ollama", "base_url": "http://127.0.0.1:11434", "models": []},
    ])
    cfg = chat_config.load()
    assert cfg["disponible"] is True
    assert cfg["base_url"] == "http://127.0.0.1:8080", "T-03: el primero vivo, no :8099"
    assert cfg["url"] == "http://127.0.0.1:8080/v1/chat/completions"
    assert cfg["privacidad"] == "local"


def test_el_timeout_por_defecto_es_60_segundos(monkeypatch):
    """U-02: el traductor no espera 180 s por defecto; sigue configurable."""
    _escaneo_controlado(monkeypatch, [
        {"label": "llama.cpp", "base_url": "http://127.0.0.1:8080", "models": ["mini"]},
    ])
    monkeypatch.delenv("AGORA_CHAT_TIMEOUT", raising=False)
    assert chat_config.DEFAULT_TIMEOUT == 60.0
    assert chat_config.load()["timeout"] == 60.0
    # la variable de entorno manda sobre el valor por defecto
    monkeypatch.setenv("AGORA_CHAT_TIMEOUT", "25")
    assert chat_config.load()["timeout"] == 25.0
    # y lo que se guarda desde Modelos se respeta
    guardado = chat_config.save(base_url="http://127.0.0.1:8080", model="mini", timeout=30)
    assert guardado["timeout"] == 30.0
    assert chat_config.load()["timeout"] == 30.0
    # sin timeout en el guardado, vuelve el defecto (60), no 180
    guardado = chat_config.save(base_url="http://127.0.0.1:8080", model="mini")
    assert guardado["timeout"] == 60.0


def test_sin_traductor_el_aviso_es_claro(client, monkeypatch):
    """T-03: sin traductor no se toca una URL muerta; la interfaz tiene de decir "Modelos"."""
    _escaneo_controlado(monkeypatch, [])
    r = client.post("/v1/ask", json={"text": "decide algo"})
    assert r.status_code == 502
    assert "traductor" in r.json()["detail"] and "Modelos" in r.json()["detail"]
    for ruta in ("/v1/questions/from-text", "/v1/state/from-text"):
        r2 = client.post(ruta, json={"text": "clasifica un comando"})
        assert r2.status_code == 502 and "traductor" in r2.json()["detail"]
    cfg = client.get("/v1/chat/config").json()
    assert cfg["config"]["disponible"] is False
    assert cfg["vivo"] is False
