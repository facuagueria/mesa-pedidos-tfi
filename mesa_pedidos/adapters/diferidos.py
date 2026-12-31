"""Un LLM y un retriever que se crean recién cuando alguien los usa.

Así el sistema arranca sin clave de Gemini ni índice, y puede aprobar los pedidos que ya
estaban esperando.
"""

from collections.abc import Callable
from threading import Lock

from mesa_pedidos.application.modelos import (
    Clasificacion,
    Fragmento,
    PedidoSolicitado,
    RespuestaConsulta,
)
from mesa_pedidos.application.puertos import LLMPort, RetrieverPort


class FaltaClave(Exception):
    """Se necesitó el LLM o el retriever y no hay clave de Gemini."""


class _Diferido[T]:
    """Crea el valor una sola vez aunque lo pidan varios hilos. Si falla, el próximo reintenta."""

    def __init__(self, crear: Callable[[], T]) -> None:
        self._crear = crear
        self._valor: T | None = None
        self._candado = Lock()

    def obtener(self) -> T:
        with self._candado:
            if self._valor is None:
                self._valor = self._crear()
            return self._valor


class LLMDiferido:
    def __init__(self, crear: Callable[[], LLMPort]) -> None:
        self._llm = _Diferido(crear)

    def clasificar(self, texto: str) -> Clasificacion:
        return self._llm.obtener().clasificar(texto)

    def extraer_pedido(self, texto: str) -> PedidoSolicitado:
        return self._llm.obtener().extraer_pedido(texto)

    def responder(
        self, pregunta: str, fragmentos: list[Fragmento], datos_cliente: str, fecha: str
    ) -> RespuestaConsulta:
        return self._llm.obtener().responder(pregunta, fragmentos, datos_cliente, fecha)


class RetrieverDiferido:
    def __init__(self, crear: Callable[[], RetrieverPort]) -> None:
        self._retriever = _Diferido(crear)

    def buscar(self, pregunta: str) -> list[Fragmento]:
        return self._retriever.obtener().buscar(pregunta)
