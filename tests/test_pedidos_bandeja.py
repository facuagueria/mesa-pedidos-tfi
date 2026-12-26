"""Los 9 pedidos de la bandeja, con el resultado completo que daba el sistema antes del refactor."""

import json
from pathlib import Path

import pytest
from falsos import LLMFalso, RetrieverFalso
from langgraph.checkpoint.memory import InMemorySaver

from evaluar import leer_bandeja
from mesa_pedidos.application.modelos import Clasificacion, ItemSolicitado, PedidoSolicitado
from mesa_pedidos.grafo import construir_grafo

REFERENCIA = Path(__file__).parent / "datos" / "pedidos_bandeja.json"
CASOS = json.loads(REFERENCIA.read_text(encoding="utf-8"))
MENSAJES = {mensaje["id"]: mensaje for mensaje in leer_bandeja()}


@pytest.mark.parametrize("caso", CASOS, ids=lambda caso: caso["id"])
def test_el_pedido_se_valida_igual_que_en_la_referencia(caso):
    items = [ItemSolicitado(**item, descripcion="") for item in caso["pedido"]["items"]]
    llm = LLMFalso(
        Clasificacion(intencion="pedido", motivo=""),
        PedidoSolicitado(**(caso["pedido"] | {"items": items})),
    )
    grafo = construir_grafo(llm, RetrieverFalso(), InMemorySaver())

    configuracion = {"configurable": {"thread_id": caso["id"]}}
    estado = grafo.invoke({"mensaje": MENSAJES[caso["id"]], "log": []}, configuracion)

    assert estado["validacion"] == caso["validacion"]
