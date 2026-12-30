"""Las consultas expuestas por MCP, para que otro programa las use sin conocer el código."""

from typing import Annotated

from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field, StringConstraints

from mesa_pedidos.application import consultas
from mesa_pedidos.application.puertos import CatalogoPort, ClientesPort
from mesa_pedidos.domain.modelos import PATRON_CUIT


def crear_servidor(catalogo: CatalogoPort, clientes: ClientesPort) -> MCPServer:
    """Arma el servidor con las dos consultas, que son de solo lectura.

    `monto_neto` es obligatorio porque el SDK ignora los argumentos desconocidos: con un
    valor por defecto, quien mande `monto` recibiría alcanza_credito=True calculado sobre 0.
    """
    servidor = MCPServer("mesa-pedidos")
    solo_lectura = ToolAnnotations(read_only_hint=True, open_world_hint=False)

    @servidor.tool(annotations=solo_lectura)
    def consultar_producto(
        sku: Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=1),
            Field(description="Código del producto, por ejemplo 'AB-1020'"),
        ],
    ) -> dict[str, object]:
        """Busca un producto del catálogo por SKU.

        Devuelve nombre, marca, rubro, unidad, precio de lista sin IVA, alícuota de IVA,
        stock disponible y depósito. Si el SKU no existe, devuelve encontrado=False y
        sugerencias de SKUs parecidos.
        """
        return consultas.consultar_producto(sku, catalogo)

    @servidor.tool(annotations=solo_lectura)
    def verificar_credito(
        cuit: Annotated[
            str,
            Field(
                pattern=PATRON_CUIT,
                description="CUIT del cliente, con o sin guiones, por ejemplo '30-71455982-2'",
            ),
        ],
        monto_neto: Annotated[
            float,
            Field(
                ge=0,
                allow_inf_nan=False,
                description="Monto neto del pedido sin IVA, en pesos, para saber si entra en el "
                "crédito. Mandar 0 para ver solo el estado de la cuenta",
            ),
        ],
    ) -> dict[str, object]:
        """Consulta la cuenta corriente de un cliente por CUIT.

        Devuelve razón social, categoría, límite de crédito, saldo actual, crédito
        disponible, días de mora, estado de la cuenta, descuento habitual y si el
        monto neto indicado entra en el crédito disponible. Si el CUIT no es de un
        cliente, devuelve encontrado=False.
        """
        return consultas.consultar_credito(cuit, clientes, monto_neto)

    return servidor
