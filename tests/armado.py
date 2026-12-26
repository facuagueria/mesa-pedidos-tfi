"""El grafo real sobre los CSV, con el LLM y el retriever que elija cada test."""

from mesa_pedidos import config
from mesa_pedidos.adapters.datos_csv import CatalogoCsv, ClientesCsv
from mesa_pedidos.adapters.grafo import construir_grafo


def armar_grafo(llm, retriever, checkpointer=None):
    return construir_grafo(
        llm=llm,
        retriever=retriever,
        catalogo=CatalogoCsv(config.CATALOGO_CSV),
        clientes=ClientesCsv(config.CLIENTES_CSV),
        checkpointer=checkpointer,
    )
