"""El servidor MCP real: el proceso que levanta otro programa y las tools que expone."""

import sys

import anyio
import pytest
from mcp import Client, StdioServerParameters
from test_tools import PEDIDO

from mesa_pedidos import config

pytestmark = pytest.mark.anyio

LIMITE_SEGUNDOS = 60


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_otro_programa_consulta_por_stdio_sin_clave_y_desde_otra_carpeta(tmp_path):
    proceso = StdioServerParameters(
        command=sys.executable,
        args=[str(config.RAIZ / "servidor_mcp.py")],
        cwd=tmp_path,
        env={"GOOGLE_API_KEY": ""},
    )

    with anyio.fail_after(LIMITE_SEGUNDOS):
        async with Client(proceso) as cliente:
            tools = (await cliente.list_tools()).tools
            conocido = await cliente.call_tool("consultar_producto", {"sku": "AB-1020"})
            inexistente = await cliente.call_tool("consultar_producto", {"sku": "ZZ-9999"})

    assert {tool.name for tool in tools} == {"consultar_producto", "verificar_credito"}
    assert conocido.structured_content["nombre"] == "Disco de corte metal 115 x 1,0 mm"
    assert conocido.structured_content["precio_lista"] == 3250.0
    assert inexistente.structured_content["error"] == "No existe el SKU ZZ-9999 en el catálogo."


async def test_no_expone_ninguna_tool_que_escriba(tmp_path, monkeypatch):
    pedidos_db = tmp_path / "pedidos.sqlite"
    monkeypatch.setattr(config, "PEDIDOS_DB", pedidos_db)

    async with Client(config.crear_servidor_mcp()) as cliente:
        tools = (await cliente.list_tools()).tools
        registro = await cliente.call_tool("registrar_pedido", PEDIDO)

    assert {tool.name for tool in tools} == {"consultar_producto", "verificar_credito"}
    assert all(tool.annotations.read_only_hint is True for tool in tools)
    assert registro.is_error is True
    assert not pedidos_db.exists()
