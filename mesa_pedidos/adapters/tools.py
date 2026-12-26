"""Los casos de uso expuestos como tools de LangChain (Clase 6).

`args_schema` valida la entrada y el docstring le explica a un modelo para qué sirve
cada una. En este proyecto no las elige un agente: `validar_pedido` llama a las dos que
consultan y `confirmar_pedido` a la que escribe, en el orden que definimos nosotros.
"""

from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, ConfigDict, Field

from mesa_pedidos.application import consultas
from mesa_pedidos.application.puertos import CatalogoPort, ClientesPort, PedidosPort
from mesa_pedidos.application.registro import registrar_pedido as registrar
from mesa_pedidos.domain.modelos import FormaPago, PedidoConfirmado, Renglon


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


class RenglonArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku: str = Field(min_length=1)
    nombre: str
    cantidad: int = Field(ge=1)
    precio_lista: float = Field(ge=0, description="Precio unitario de lista, sin IVA")
    descuento: float = Field(ge=0, le=100, description="Porcentaje de descuento aplicado")
    neto: float = Field(ge=0, description="Neto del renglón, con descuento y sin IVA")
    iva: float = Field(ge=0, description="Monto de IVA del renglón")
    deposito: str


class RegistrarPedidoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mensaje_id: str = Field(min_length=1, description="Id del mensaje que originó el pedido")
    cuit: str = Field(
        pattern=r"^\d{2}-?\d{8}-?\d$", description="CUIT del cliente, con o sin guiones"
    )
    forma_pago: FormaPago
    renglones: list[RenglonArgs] = Field(min_length=1)
    comentario: str = Field(default="", description="Lo que escribió quien aprobó el pedido")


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


def crear_registrar_pedido(pedidos: PedidosPort) -> BaseTool:
    @tool(args_schema=RegistrarPedidoArgs)
    def registrar_pedido(
        mensaje_id: str,
        cuit: str,
        forma_pago: FormaPago,
        renglones: list[RenglonArgs],
        comentario: str = "",
    ) -> dict:
        """Guarda un pedido. ESCRIBE: usar solo después de que una persona lo aprobó.

        Devuelve los totales del pedido guardado y si es nuevo. Si el mensaje ya tenía un
        pedido, no lo cambia: devuelve nuevo=False y los totales del que estaba.
        """
        pedido = PedidoConfirmado(
            mensaje_id=mensaje_id,
            cuit=cuit,
            forma_pago=forma_pago,
            renglones=[Renglon(**renglon.model_dump()) for renglon in renglones],
            comentario=comentario,
        )
        registro = registrar(pedido, pedidos)
        return {
            "mensaje_id": mensaje_id,
            "nuevo": registro.nuevo,
            "neto": registro.pedido.neto,
            "iva": registro.pedido.iva,
            "total": registro.pedido.total,
        }

    return registrar_pedido
