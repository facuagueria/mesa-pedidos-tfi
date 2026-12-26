"""El grafo real sobre los CSV, con el LLM, el retriever y los pedidos que elija cada test."""

from falsos import PedidosEnMemoria

from mesa_pedidos import config
from mesa_pedidos.adapters.datos_csv import CatalogoCsv, ClientesCsv
from mesa_pedidos.adapters.grafo import construir_grafo


def armar_grafo(llm, retriever, checkpointer=None, pedidos=None):
    return construir_grafo(
        llm=llm,
        retriever=retriever,
        catalogo=CatalogoCsv(config.CATALOGO_CSV),
        clientes=ClientesCsv(config.CLIENTES_CSV),
        pedidos=PedidosEnMemoria() if pedidos is None else pedidos,
        checkpointer=checkpointer,
    )
