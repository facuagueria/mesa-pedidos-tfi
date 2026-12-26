"""El adaptador del LLM con un modelo de chat falso: qué le manda y qué devuelve."""

from langchain_core.runnables import RunnableLambda

from mesa_pedidos.adapters import llm as adaptador
from mesa_pedidos.adapters.llm import LangChainLLM, formatear_contexto
from mesa_pedidos.application.modelos import (
    Cita,
    Clasificacion,
    Fragmento,
    ItemSolicitado,
    PedidoSolicitado,
    RespuestaConsulta,
)

FRAGMENTOS = [
    Fragmento("Zona 5 - Patagonia: flete $175.000 por envio.", "logistica_fletes_2026.pdf", 1),
    Fragmento("Herramienta electrica: 12 meses.", "politica_devoluciones_2026.pdf", 1),
]


class ChatFalso:
    """Devuelve una respuesta fija por esquema y guarda los mensajes que recibió."""

    def __init__(self, *respuestas):
        self.respuestas = {type(r): r for r in respuestas}
        self.mensajes = []

    def with_structured_output(self, esquema):
        def responder(entrada):
            self.mensajes = [m.content for m in entrada.to_messages()]
            return self.respuestas[esquema]

        return RunnableLambda(responder)


def test_el_contexto_lleva_documento_y_pagina_delante_de_cada_fragmento():
    contexto = formatear_contexto(FRAGMENTOS)

    assert "[logistica_fletes_2026.pdf, pág. 1]\nZona 5" in contexto
    assert "[politica_devoluciones_2026.pdf, pág. 1]" in contexto


def test_clasificar_manda_el_texto_del_cliente_delimitado():
    chat = ChatFalso(adaptador.Clasificacion(intencion="pedido", motivo="pide discos"))

    clasificacion = LangChainLLM(chat).clasificar("quiero {10} discos")

    assert clasificacion == Clasificacion("pedido", "pide discos")
    assert "<<<\nquiero {10} discos\n>>>" in chat.mensajes[1]


def test_extraer_pedido_devuelve_los_items_como_modelos():
    chat = ChatFalso(
        adaptador.PedidoExtraido(
            items=[{"sku": "AB-1020", "cantidad": 5, "descripcion": "discos"}],
            forma_pago="anticipado",
            destino="Rosario",
        )
    )

    assert LangChainLLM(chat).extraer_pedido("...") == PedidoSolicitado(
        items=[ItemSolicitado("AB-1020", 5, "discos")],
        forma_pago="anticipado",
        destino="Rosario",
    )


def test_responder_manda_el_contexto_y_limpia_las_entidades_html():
    chat = ChatFalso(
        adaptador.RespuestaConsulta(
            razonamiento="zona 5",
            respuesta="Productos qu&iacute;micos",
            citas=[adaptador.Cita(documento="logistica_fletes_2026.pdf", pagina=1)],
            contexto_suficiente=True,
        )
    )

    respuesta = LangChainLLM(chat).responder(
        "¿flete a Neuquén?", FRAGMENTOS, datos_cliente="Categoría A", fecha="2026-09-21"
    )

    assert respuesta == RespuestaConsulta(
        "zona 5", "Productos químicos", [Cita("logistica_fletes_2026.pdf", 1)], True
    )
    for dato in ("¿flete a Neuquén?", "Categoría A", "2026-09-21", "Zona 5 - Patagonia"):
        assert dato in chat.mensajes[1]
