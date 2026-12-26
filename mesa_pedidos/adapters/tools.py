"""Los casos de uso de lectura, expuestos como tools de LangChain (Clase 6).

`args_schema` valida la entrada y el docstring le explica a un modelo para qué sirve
cada una. En este proyecto no las elige un agente: las llama `validar_pedido`, en el
orden que definimos nosotros.
"""

from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field

from mesa_pedidos.application import consultas
from mesa_pedidos.application.puertos import CatalogoPort, ClientesPort


class ConsultarProductoArgs(BaseModel):
    sku: str = Field(description="Código del producto, por ejemplo 'AB-1020'")


class VerificarCreditoArgs(BaseModel):
    cuit: str = Field(
        description="CUIT del cliente, con o sin guiones, por ejemplo '30-71455982-2'"
    )
    monto_neto: float = Field(
        default=0.0,
        ge=0,
        description="Monto neto del pedido sin IVA, en pesos, para saber si entra en el crédito",
    )


def crear_consultar_producto(catalogo: CatalogoPort) -> BaseTool:
    @tool(args_schema=ConsultarProductoArgs)
    def consultar_producto(sku: str) -> dict:
        """Busca un producto del catálogo por SKU.

        Devuelve nombre, marca, rubro, precio de lista sin IVA, alícuota de IVA, stock
        disponible y depósito. Si el SKU no existe, devuelve encontrado=False y
        sugerencias de SKUs parecidos.
        """
        return consultas.consultar_producto(sku, catalogo)

    return consultar_producto


def crear_verificar_credito(clientes: ClientesPort) -> BaseTool:
    @tool(args_schema=VerificarCreditoArgs)
    def verificar_credito(cuit: str, monto_neto: float = 0.0) -> dict:
        """Consulta la cuenta corriente de un cliente por CUIT.

        Devuelve razón social, categoría, límite de crédito, saldo actual, crédito
        disponible, días de mora, estado de la cuenta, descuento habitual y si el
        monto neto indicado entra en el crédito disponible.
        """
        return consultas.consultar_credito(cuit, clientes, monto_neto)

    return verificar_credito
