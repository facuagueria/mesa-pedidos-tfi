"""La API real con un LLM falso, para probar el contenedor sin clave de Gemini."""

from falsos import LLMFalso
from fastapi import FastAPI

from mesa_pedidos import config
from mesa_pedidos.application.modelos import Clasificacion, ItemSolicitado, PedidoSolicitado


def crear_api() -> FastAPI:
    """Entiende cualquier mensaje como un pedido de 100 discos AB-1020."""
    config.crear_llm = lambda: LLMFalso(
        Clasificacion(intencion="pedido", motivo=""),
        PedidoSolicitado(
            items=[ItemSolicitado(sku="AB-1020", cantidad=100, descripcion="")],
            forma_pago="cuenta_corriente",
        ),
    )
    return config.crear_api()
