"""El caso de uso del RAG con un LLM y un retriever falsos: sin LangChain y sin índice."""

from falsos import LLMFalso, RetrieverFalso

from mesa_pedidos.application.modelos import Cita, Fragmento, RespuestaConsulta
from mesa_pedidos.application.respuestas import responder_pregunta

FRAGMENTO = Fragmento("Zona 5: flete $175.000", "logistica.pdf", 1)


def responder(citas):
    llm = LLMFalso(RespuestaConsulta("", "$175.000", citas, True))
    respuesta = responder_pregunta(
        "¿flete a Neuquén?", RetrieverFalso(FRAGMENTO), llm, datos_cliente="Categoría A"
    )
    return respuesta, llm


def test_responde_con_los_fragmentos_que_trajo_el_retriever():
    respuesta, llm = responder([Cita("logistica.pdf", 1)])

    assert respuesta.respuesta == "$175.000"
    assert respuesta.citas == [Cita("logistica.pdf", 1)]
    assert llm.fragmentos == [FRAGMENTO]


def test_se_descartan_las_citas_a_paginas_que_no_se_recuperaron():
    respuesta, _ = responder([Cita("logistica.pdf", 1), Cita("logistica.pdf", 9)])

    assert respuesta.citas == [Cita("logistica.pdf", 1)]
