from fastapi.testclient import TestClient

from mesa_pedidos import config


def test_health_responde_sin_clave(sin_clave):
    respuesta = TestClient(config.crear_api()).get("/health")

    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "ok", "clave_configurada": False}


def test_health_informa_que_hay_clave_sin_mostrarla(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "clave-secreta")

    respuesta = TestClient(config.crear_api()).get("/health")

    assert respuesta.status_code == 200
    assert respuesta.json()["clave_configurada"] is True
    assert "clave-secreta" not in respuesta.text
