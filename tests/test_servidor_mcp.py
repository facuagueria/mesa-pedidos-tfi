"""El servidor MCP visto por un cliente: qué tools ofrece y qué responden."""

import pytest
from mcp import Client
from test_consultas import CATALOGO

from mesa_pedidos.adapters.servidor_mcp import crear_servidor

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_el_cliente_descubre_la_tool_y_como_usarla():
    async with Client(crear_servidor(CATALOGO)) as cliente:
        tools = (await cliente.list_tools()).tools

    assert [tool.name for tool in tools] == ["consultar_producto"]
    [tool] = tools
    assert "SKU" in tool.description
    assert tool.input_schema["properties"]["sku"]["description"]
    assert tool.input_schema["required"] == ["sku"]
    assert tool.annotations.read_only_hint is True


async def test_un_sku_conocido_devuelve_los_datos_del_producto():
    async with Client(crear_servidor(CATALOGO)) as cliente:
        resultado = await cliente.call_tool("consultar_producto", {"sku": "HE-4330"})

    assert resultado.is_error is False
    assert resultado.structured_content == {
        "encontrado": True,
        "sku": "HE-4330",
        "nombre": "Producto de prueba",
        "rubro": "Abrasivos",
        "marca": "Genérica",
        "unidad": "unidad",
        "precio_lista": 100.0,
        "alicuota_iva": 21.0,
        "stock": 10_000,
        "deposito": "Cordoba",
    }


async def test_un_sku_inexistente_no_es_un_error_y_trae_sugerencias():
    async with Client(crear_servidor(CATALOGO)) as cliente:
        resultado = await cliente.call_tool("consultar_producto", {"sku": "HE-4331"})

    assert resultado.is_error is False
    assert resultado.structured_content["encontrado"] is False
    assert resultado.structured_content["sugerencias"] == ["HE-4330"]
