import pytest


@pytest.fixture
def sin_clave(monkeypatch):
    """Borra las claves del entorno, porque quien corre los tests puede tener un `.env`."""
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
