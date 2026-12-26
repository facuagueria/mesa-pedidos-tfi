from langchain_core.embeddings import DeterministicFakeEmbedding

from mesa_pedidos import config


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

    def buscar(tipo):
        monkeypatch.setattr(config, "RETRIEVER", tipo)
        return config.crear_retriever().buscar("el atornillador HE-4330 viene con bateria?")

    hibrido, denso = buscar("hibrido"), buscar("denso")

    assert len(hibrido) == len(denso) == 4
    # Los embeddings son al azar: si aparece el código exacto, lo encontró BM25
    assert any("HE-4330" in fragmento.texto for fragmento in hibrido)
    assert hibrido != denso
