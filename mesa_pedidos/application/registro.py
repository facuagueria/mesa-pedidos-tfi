"""El caso de uso de escritura: registrar un pedido que ya aprobó una persona."""

from dataclasses import dataclass

from mesa_pedidos.application.puertos import PedidosPort
from mesa_pedidos.domain.modelos import PedidoConfirmado


@dataclass(frozen=True)
class Registro:
    """El pedido que quedó guardado, y si se guardó ahora o ya estaba."""

    pedido: PedidoConfirmado
    nuevo: bool


def registrar_pedido(pedido: PedidoConfirmado, pedidos: PedidosPort) -> Registro:
    """Guarda un solo pedido por mensaje. Si ya había uno, devuelve ese y no lo pisa."""
    if pedidos.guardar(pedido):
        return Registro(pedido, nuevo=True)
    return Registro(pedidos.buscar(pedido.mensaje_id), nuevo=False)
