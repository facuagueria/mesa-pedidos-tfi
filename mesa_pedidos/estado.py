"""El estado que viaja por el grafo (Clase 7).

`EstadoPedido` es el único canal entre nodos: lo que no quedó escrito acá no se
puede auditar después. Cada nodo devuelve solo los campos que cambió.
"""

from operator import add
from typing import Annotated, TypedDict


class EstadoPedido(TypedDict, total=False):
    # Entrada: el mensaje tal como viene de bandeja.jsonl
    mensaje: dict
    # cargar_cliente: la fila de clientes.csv, o None si el CUIT no existe
    cliente: dict | None
    # clasificar
    intencion: str
    motivo_clasificacion: str
    # responder_consulta: respuesta, citas y contexto_suficiente
    respuesta: dict
    # extraer_pedido: el PedidoSolicitado como dict
    pedido: dict
    # validar_pedido: decisión, renglones, totales y alertas
    validacion: dict
    # aprobacion_humana: lo que contestó la persona
    decision_humana: dict
    # Hojas: cómo terminó el mensaje (respondido, confirmado, rechazado, derivado)
    resultado: str
    # Con el reducer `add` cada nodo agrega sus líneas en vez de pisar las anteriores
    log: Annotated[list[str], add]
