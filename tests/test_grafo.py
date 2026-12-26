"""El grafo de punta a punta con un LLM falso: ruteo, interrupt y retomar."""

import sqlite3

import pytest
from armado import armar_grafo
from falsos import LLMFalso, RetrieverFalso
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from pydantic import ValidationError

from mesa_pedidos.adapters.grafo import construir_grafo, dibujar, es_error_transitorio
from mesa_pedidos.application.modelos import (
    Cita,
    Clasificacion,
    ItemSolicitado,
    PedidoSolicitado,
    RespuestaConsulta,
)


def mensaje(cuit, texto="..."):
    return {"mensaje": {"id": "TEST", "cuit": cuit, "texto": texto}, "log": []}


def pedido(*items, forma_pago="cuenta_corriente"):
    return PedidoSolicitado(
        items=[
            ItemSolicitado(sku=sku, cantidad=cantidad, descripcion="") for sku, cantidad in items
        ],
        forma_pago=forma_pago,
    )


CONFIG = {"configurable": {"thread_id": "TEST"}}


def test_una_consulta_se_responde_con_cita():
    llm = LLMFalso(
        Clasificacion(intencion="consulta", motivo="pregunta por el flete"),
        RespuestaConsulta(
            razonamiento="",
            respuesta="$175.000",
            citas=[Cita(documento="logistica.pdf", pagina=1)],
            contexto_suficiente=True,
        ),
    )
    grafo = armar_grafo(llm=llm, retriever=RetrieverFalso())

    final = grafo.invoke(mensaje("30-69874512-2"))

    assert final["resultado"] == "respondido"
    assert final["respuesta"]["citas"] == [{"documento": "logistica.pdf", "pagina": 1}]
    # Con el reducer, el log tiene una línea por nodo y no solo la última
    assert [linea.split(":")[0] for linea in final["log"]] == [
        "cargar_cliente",
        "clasificar",
        "responder_consulta",
    ]


def test_un_reclamo_se_deriva_sin_pasar_por_el_pedido():
    llm = LLMFalso(Clasificacion(intencion="derivar", motivo="reclamo por faltante"))
    final = armar_grafo(llm=llm, retriever=RetrieverFalso()).invoke(mensaje("30-71455982-2"))

    assert final["resultado"] == "derivado"
    assert "pedido" not in final


def test_un_pedido_rutinario_tambien_espera_a_una_persona():
    llm = LLMFalso(
        Clasificacion(intencion="pedido", motivo="pide discos"), pedido(("AB-1020", 100))
    )
    grafo = armar_grafo(llm=llm, retriever=RetrieverFalso(), checkpointer=InMemorySaver())

    frenado = grafo.invoke(mensaje("30-71455982-2"), CONFIG)

    assert "resultado" not in frenado
    assert grafo.get_state(CONFIG).interrupts[0].value["alertas"] == []

    final = grafo.invoke(Command(resume={"aprobado": True}), CONFIG)

    assert final["resultado"] == "confirmado"


@pytest.mark.parametrize("respuesta", ["si", {"aprobado": "no"}, {"comentario": "dale"}])
def test_una_respuesta_invalida_no_aprueba_ni_traba_el_pedido(respuesta, tmp_path):
    llm = LLMFalso(
        Clasificacion(intencion="pedido", motivo="pide discos"), pedido(("AB-1020", 100))
    )
    with sqlite3.connect(tmp_path / "checkpoints.sqlite", check_same_thread=False) as conexion:
        grafo = armar_grafo(llm, RetrieverFalso(), SqliteSaver(conexion))
        grafo.invoke(mensaje("30-71455982-2"), CONFIG)

        with pytest.raises(ValidationError):
            grafo.invoke(Command(resume=respuesta), CONFIG)
        assert "resultado" not in grafo.get_state(CONFIG).values

        final = grafo.invoke(Command(resume={"aprobado": False, "comentario": "no va"}), CONFIG)

    assert final["resultado"] == "rechazado"


def test_un_pedido_sin_credito_frena_y_se_retoma_desde_otro_proceso(tmp_path):
    llm = LLMFalso(
        Clasificacion(intencion="pedido", motivo="pide amoladoras"), pedido(("HE-4180", 3))
    )
    archivo = tmp_path / "checkpoints.sqlite"

    # Primera "terminal": corre hasta el interrupt y se cierra
    with sqlite3.connect(archivo, check_same_thread=False) as conexion:
        grafo = armar_grafo(llm, RetrieverFalso(), SqliteSaver(conexion))
        grafo.invoke(mensaje("30-70988341-7"), CONFIG)
        payload = grafo.get_state(CONFIG).interrupts[0].value

    assert payload["razon_social"] == "Metalurgica San Jorge S.A."
    assert payload["credito_disponible"] == 1_550_000
    assert payload["renglones"][0]["sku"] == "HE-4180"
    assert payload["alertas"]

    # Segunda "terminal": otro grafo, otra conexión, mismo archivo y mismo thread_id
    with sqlite3.connect(archivo, check_same_thread=False) as conexion:
        grafo = armar_grafo(llm, RetrieverFalso(), SqliteSaver(conexion))
        final = grafo.invoke(Command(resume={"aprobado": False, "comentario": "sin cupo"}), CONFIG)

    assert final["resultado"] == "rechazado"
    assert final["log"][-1] == "rechazar_pedido: lo rechazó una persona: sin cupo"


def test_si_gerencia_aprueba_se_confirma():
    llm = LLMFalso(
        Clasificacion(intencion="pedido", motivo="pide amoladoras"), pedido(("HE-4180", 3))
    )
    grafo = armar_grafo(llm=llm, retriever=RetrieverFalso(), checkpointer=InMemorySaver())

    grafo.invoke(mensaje("30-70988341-7"), CONFIG)
    final = grafo.invoke(Command(resume={"aprobado": True, "comentario": "ok"}), CONFIG)

    assert final["resultado"] == "confirmado"


def test_solo_se_reintentan_los_errores_pasajeros():
    assert es_error_transitorio(Exception("429 RESOURCE_EXHAUSTED: quota exceeded"))
    assert not es_error_transitorio(Exception("400 INVALID_ARGUMENT: schema"))


def test_solo_se_confirma_despues_de_la_aprobacion_humana():
    aristas = construir_grafo(*[object()] * 5).get_graph().edges

    assert {a.source for a in aristas if a.target == "confirmar_pedido"} == {"aprobacion_humana"}


def test_el_grafo_se_puede_dibujar_sin_llm_ni_indice():
    assert "validar_pedido -. &nbsp;humano&nbsp; .-> aprobacion_humana;" in dibujar()
