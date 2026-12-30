"""Las consultas expuestas por MCP, para que otro programa las use sin conocer el código."""

from typing import Annotated

from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

from mesa_pedidos.application import consultas
from mesa_pedidos.application.puertos import CatalogoPort


def crear_servidor(catalogo: CatalogoPort) -> MCPServer:
    servidor = MCPServer("mesa-pedidos")

    @servidor.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
    def consultar_producto(
        sku: Annotated[str, Field(description="Código del producto, por ejemplo 'AB-1020'")],
    ) -> dict[str, object]:
        """Busca un producto del catálogo por SKU.

        Devuelve nombre, marca, rubro, unidad, precio de lista sin IVA, alícuota de IVA,
        stock disponible y depósito. Si el SKU no existe, devuelve encontrado=False y
        sugerencias de SKUs parecidos.
        """
        return consultas.consultar_producto(sku, catalogo)

    return servidor
