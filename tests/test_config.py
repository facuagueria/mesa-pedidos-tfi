import pytest
from armado import armar_grafo
from falsos import LLMFalso, RetrieverFalso
from langchain_core.embeddings import DeterministicFakeEmbedding
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from test_grafo import CONFIG, mensaje, pedido

from mesa_pedidos import config
from mesa_pedidos.adapters.diferidos import FaltaClave
from mesa_pedidos.adapters.pedidos_sqlite import PedidosSqlite
from mesa_pedidos.application.modelos import Clasificacion


@pytest.fixture
def artefactos(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DIR_INDICE", tmp_path / "indice")
    monkeypatch.setattr(config, "PEDIDOS_DB", tmp_path / "pedidos.sqlite")


def test_existen_los_datos_de_entrada():
    for ruta in (
        config.CATALOGO_CSV,
        config.CLIENTES_CSV,
        config.BANDEJA_JSONL,
        config.GOLDEN_SET_JSON,
    ):
        assert ruta.is_file(), f"Falta {ruta.name} en datos/"


def test_estan_los_cuatro_pdf_de_politicas():
    assert len(list(config.DIR_POLITICAS.glob("*.pdf"))) == 4


def test_retriever_elige_entre_busqueda_hibrida_y_densa(tmp_path, monkeypatch):
    embeddings = DeterministicFakeEmbedding(size=32)
    monkeypatch.setattr(config.indexado, "crear_embeddings", lambda modelo: embeddings)
    monkeypatch.setattr(config, "DIR_INDICE", tmp_path)
    monkeypatch.setenv("GOOGLE_API_KEY", "falsa")

    def buscar(tipo):
        monkeypatch.setattr(config, "RETRIEVER", tipo)
        return config.crear_retriever().buscar("el atornillador HE-4330 viene con bateria?")

    hibrido, denso = buscar("hibrido"), buscar("denso")

    assert len(hibrido) == len(denso) == 4
    # Los embeddings son al azar: si aparece el código exacto, lo encontró BM25
    assert any("HE-4330" in fragmento.texto for fragmento in hibrido)
    assert hibrido != denso


def test_el_grafo_se_arma_sin_clave_y_sin_crear_el_indice(sin_clave, artefactos):
    grafo = config.crear_grafo(InMemorySaver())

    assert "aprobacion_humana" in grafo.get_graph().nodes
    assert not config.DIR_INDICE.exists()


def test_un_mensaje_nuevo_sin_clave_avisa_que_falta(sin_clave, artefactos):
    grafo = config.crear_grafo(InMemorySaver())

    with pytest.raises(FaltaClave):
        grafo.invoke(mensaje("30-71455982-2"), CONFIG)


def test_un_pedido_en_espera_se_aprueba_sin_clave(sin_clave, artefactos):
    checkpointer = InMemorySaver()
    llm = LLMFalso(Clasificacion(intencion="pedido", motivo=""), pedido(("AB-1020", 100)))
    armar_grafo(llm, RetrieverFalso(), checkpointer).invoke(mensaje("30-71455982-2"), CONFIG)

    final = config.crear_grafo(checkpointer).invoke(Command(resume={"aprobado": True}), CONFIG)

    assert final["resultado"] == "confirmado"
    assert PedidosSqlite(config.PEDIDOS_DB).buscar("TEST").total == 346_060


@pytest.mark.parametrize("crear", [config.crear_llm, config.crear_retriever])
def test_una_clave_vacia_cuenta_como_faltante(crear, monkeypatch, artefactos):
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    with pytest.raises(FaltaClave):
        crear()
