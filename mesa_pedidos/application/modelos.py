"""Lo que entra y sale del LLM y del retriever, en Python puro."""

from dataclasses import dataclass
from typing import Literal

from mesa_pedidos.domain.modelos import FormaPago


@dataclass(frozen=True)
class Clasificacion:
    intencion: Literal["consulta", "pedido", "derivar"]
    motivo: str


@dataclass(frozen=True)
class ItemSolicitado:
    sku: str
    cantidad: int
    descripcion: str


@dataclass(frozen=True)
class PedidoSolicitado:
    """El pedido tal como lo escribió el cliente, sin buscarlo todavía en el catálogo."""

    items: list[ItemSolicitado]
    forma_pago: FormaPago
    plazo_dias: int | None = None
    descuento_solicitado: float | None = None
    destino: str | None = None


@dataclass(frozen=True)
class Fragmento:
    """Un trozo de las políticas, con la página de donde salió."""

    texto: str
    documento: str
    pagina: int


@dataclass(frozen=True)
class Cita:
    documento: str
    pagina: int


@dataclass(frozen=True)
class RespuestaConsulta:
    razonamiento: str
    respuesta: str
    citas: list[Cita]
    contexto_suficiente: bool
