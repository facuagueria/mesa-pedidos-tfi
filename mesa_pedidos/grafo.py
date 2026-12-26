"""El cableado: nodos, aristas, routers y checkpointer (Clase 7).

Acá no hay lógica de negocio. Este archivo solo dice qué nodo va después de cuál,
y en las bifurcaciones qué string del router lleva a qué nodo. Así el ruteo queda
declarado en el grafo, se puede dibujar y se puede evaluar.

Para ver el dibujo:

    uv run python -m mesa_pedidos.grafo
"""

import sqlite3
from functools import partial

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import RetryPolicy

from mesa_pedidos import config, nodos
from mesa_pedidos.adapters.datos_csv import CatalogoCsv, ClientesCsv
from mesa_pedidos.adapters.llm import crear_llm
from mesa_pedidos.adapters.retriever import crear_retriever
from mesa_pedidos.adapters.tools import crear_consultar_producto, crear_verificar_credito
from mesa_pedidos.application.puertos import (
    CatalogoPort,
    ClientesPort,
    LLMPort,
    RetrieverPort,
)
from mesa_pedidos.estado import EstadoPedido

# Los nodos que llaman al LLM reintentan solo ante errores pasajeros: cuota agotada
# del free tier (429), servicio no disponible (503) o timeout. Un error de otro tipo
# (una clave inválida, un esquema que Gemini no acepta) no se arregla reintentando,
# así que sale enseguida y se ve.
ERRORES_TRANSITORIOS = ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE", "timed out", "Timeout")


def es_error_transitorio(error: Exception) -> bool:
    texto = f"{type(error).__name__}: {error}"
    return any(marca in texto for marca in ERRORES_TRANSITORIOS)


REINTENTOS_LLM = RetryPolicy(
    max_attempts=3, initial_interval=5.0, backoff_factor=2.0, retry_on=es_error_transitorio
)


def abrir_checkpointer() -> SqliteSaver:
    """Checkpointer sobre archivo: sobrevive a cerrar la terminal (InMemorySaver no)."""
    config.DIR_ARTEFACTOS.mkdir(exist_ok=True)
    conexion = sqlite3.connect(config.CHECKPOINTS_DB, check_same_thread=False)
    return SqliteSaver(conexion)


def construir_grafo(
    llm: LLMPort | None = None,
    retriever: RetrieverPort | None = None,
    checkpointer: BaseCheckpointSaver | None = None,
    catalogo: CatalogoPort | None = None,
    clientes: ClientesPort | None = None,
) -> CompiledStateGraph:
    llm = llm or crear_llm()
    retriever = retriever or crear_retriever()
    catalogo = catalogo or CatalogoCsv(config.CATALOGO_CSV)
    clientes = clientes or ClientesCsv(config.CLIENTES_CSV)

    grafo = StateGraph(EstadoPedido)

    grafo.add_node("cargar_cliente", partial(nodos.cargar_cliente, clientes=clientes))
    grafo.add_node("clasificar", partial(nodos.clasificar, llm=llm), retry_policy=REINTENTOS_LLM)
    grafo.add_node(
        "responder_consulta",
        partial(nodos.responder_consulta, llm=llm, retriever=retriever),
        retry_policy=REINTENTOS_LLM,
    )
    grafo.add_node(
        "extraer_pedido", partial(nodos.extraer_pedido, llm=llm), retry_policy=REINTENTOS_LLM
    )
    grafo.add_node(
        "validar_pedido",
        partial(
            nodos.validar_pedido,
            consultar_producto=crear_consultar_producto(catalogo),
            verificar_credito=crear_verificar_credito(clientes),
        ),
    )
    grafo.add_node("aprobacion_humana", nodos.aprobacion_humana)
    grafo.add_node("confirmar_pedido", nodos.confirmar_pedido)
    grafo.add_node("rechazar_pedido", nodos.rechazar_pedido)
    grafo.add_node("derivar_humano", nodos.derivar_humano)

    grafo.add_edge(START, "cargar_cliente")
    grafo.add_edge("cargar_cliente", "clasificar")

    # Los tres routers: función que devuelve un string + mapa de string a nodo
    grafo.add_conditional_edges(
        "clasificar",
        nodos.ruta_por_intencion,
        {
            "consulta": "responder_consulta",
            "pedido": "extraer_pedido",
            "derivar": "derivar_humano",
        },
    )
    grafo.add_edge("extraer_pedido", "validar_pedido")
    grafo.add_conditional_edges(
        "validar_pedido",
        nodos.ruta_por_validacion,
        {
            "confirmar": "confirmar_pedido",
            "humano": "aprobacion_humana",
            "rechazar": "rechazar_pedido",
            "derivar": "derivar_humano",
        },
    )
    grafo.add_conditional_edges(
        "aprobacion_humana",
        nodos.ruta_post_aprobacion,
        {"aprueba": "confirmar_pedido", "rechaza": "rechazar_pedido"},
    )

    # Las hojas
    for hoja in ("responder_consulta", "confirmar_pedido", "rechazar_pedido", "derivar_humano"):
        grafo.add_edge(hoja, END)

    return grafo.compile(checkpointer=checkpointer)


def dibujar() -> str:
    """El grafo en Mermaid. No ejecuta ningún nodo, así que no necesita LLM ni índice."""
    sin_uso = object()
    return construir_grafo(llm=sin_uso, retriever=sin_uso).get_graph().draw_mermaid()


if __name__ == "__main__":
    print(dibujar())
