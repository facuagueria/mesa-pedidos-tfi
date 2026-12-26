"""Los 9 pedidos de la bandeja, con un LLM falso que los extrae bien.

La validación se compara contra el resultado completo que daba el sistema antes del
refactor, y la ruta y el freno contra el golden set.
"""

import json
from pathlib import Path

import pytest
from armado import armar_grafo
from falsos import LLMFalso, RetrieverFalso
from langgraph.checkpoint.memory import InMemorySaver

from evaluar import comparar, correr_caso, leer_bandeja
from mesa_pedidos import config
from mesa_pedidos.application.modelos import Clasificacion, ItemSolicitado, PedidoSolicitado

REFERENCIA = Path(__file__).parent / "datos" / "pedidos_bandeja.json"
CASOS = json.loads(REFERENCIA.read_text(encoding="utf-8"))
MENSAJES = {mensaje["id"]: mensaje for mensaje in leer_bandeja()}
GOLDEN = {c["id"]: c for c in json.loads(config.GOLDEN_SET_JSON.read_text("utf-8"))["casos"]}


def armar_grafo_para(caso):
    items = [ItemSolicitado(**item, descripcion="") for item in caso["pedido"]["items"]]
    llm = LLMFalso(
        Clasificacion(intencion="pedido", motivo=""),
        PedidoSolicitado(**(caso["pedido"] | {"items": items})),
    )
    return armar_grafo(llm, RetrieverFalso(), InMemorySaver())


@pytest.mark.parametrize("caso", CASOS, ids=lambda caso: caso["id"])
def test_el_pedido_se_valida_igual_que_en_la_referencia(caso):
    configuracion = {"configurable": {"thread_id": caso["id"]}}
    estado = armar_grafo_para(caso).invoke(
        {"mensaje": MENSAJES[caso["id"]], "log": []}, configuracion
    )

    assert estado["validacion"] == caso["validacion"]


@pytest.mark.parametrize("caso", CASOS, ids=lambda caso: caso["id"])
def test_la_ruta_y_el_freno_coinciden_con_el_golden_set(caso):
    obtenido = correr_caso(armar_grafo_para(caso), MENSAJES[caso["id"]])

    assert obtenido["ruta"] == GOLDEN[caso["id"]]["ruta"]
    assert obtenido["freno"] is (caso["id"] != "MSG-017")
    assert comparar(obtenido, GOLDEN[caso["id"]])["freno_ok"]
