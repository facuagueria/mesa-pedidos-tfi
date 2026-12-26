"""Un LLM y un retriever que cumplen los puertos sin red ni librerías."""

from mesa_pedidos.application.modelos import (
    Clasificacion,
    Fragmento,
    PedidoSolicitado,
    RespuestaConsulta,
)


class LLMFalso:
    """Devuelve la respuesta fija que corresponde a cada método."""

    def __init__(self, *respuestas):
        self.respuestas = {type(r): r for r in respuestas}
        self.fragmentos = []

    def clasificar(self, texto):
        return self.respuestas[Clasificacion]

    def extraer_pedido(self, texto):
        return self.respuestas[PedidoSolicitado]

    def responder(self, pregunta, fragmentos, datos_cliente, fecha):
        self.fragmentos = fragmentos
        return self.respuestas[RespuestaConsulta]


class RetrieverFalso:
    def __init__(self, *fragmentos):
        self.fragmentos = list(fragmentos) or [
            Fragmento("Zona 5 - Patagonia: flete $175.000", "logistica.pdf", 1)
        ]

    def buscar(self, pregunta):
        return self.fragmentos
