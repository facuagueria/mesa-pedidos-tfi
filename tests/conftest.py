import pytest

from mesa_pedidos import config


@pytest.fixture
def sin_clave(monkeypatch):
    """Borra las claves del entorno, porque quien corre los tests puede tener un `.env`."""
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


@pytest.fixture
def artefactos(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DIR_INDICE", tmp_path / "indice")
    monkeypatch.setattr(config, "CHECKPOINTS_DB", tmp_path / "checkpoints.sqlite")
    monkeypatch.setattr(config, "PEDIDOS_DB", tmp_path / "pedidos.sqlite")
