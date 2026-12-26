"""Lo que la aplicación necesita del exterior, sin decir con qué tecnología se cumple."""

from typing import Protocol

from mesa_pedidos.application.modelos import (
    Clasificacion,
    Fragmento,
    PedidoSolicitado,
    RespuestaConsulta,
)
from mesa_pedidos.domain.modelos import Cliente, PedidoConfirmado, Producto


class CatalogoPort(Protocol):
    def buscar(self, sku: str) -> Producto | None: ...

    def parecidos(self, sku: str) -> list[str]:
        """Los SKU del catálogo más parecidos, para sugerir cuando uno no existe."""
        ...


class ClientesPort(Protocol):
    def buscar(self, cuit: str) -> Cliente | None:
        """Recibe el CUIT solo con dígitos."""
        ...


class PedidosPort(Protocol):
    def guardar(self, pedido: PedidoConfirmado) -> bool:
        """Devuelve False, sin cambiar nada, si ese mensaje ya tenía un pedido."""
        ...

    def buscar(self, mensaje_id: str) -> PedidoConfirmado | None: ...


class RetrieverPort(Protocol):
    def buscar(self, pregunta: str) -> list[Fragmento]:
        """Los fragmentos de las políticas más relevantes, del mejor al peor."""
        ...


class LLMPort(Protocol):
    def clasificar(self, texto: str) -> Clasificacion: ...

    def extraer_pedido(self, texto: str) -> PedidoSolicitado: ...

    def responder(
        self, pregunta: str, fragmentos: list[Fragmento], datos_cliente: str, fecha: str
    ) -> RespuestaConsulta:
        """Responde solo con los fragmentos, y avisa si no alcanzan."""
        ...
