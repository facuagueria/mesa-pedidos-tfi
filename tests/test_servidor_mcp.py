"""El servidor MCP visto por un cliente: qué tools ofrece y qué responden."""

import pytest
from mcp import Client
from test_consultas import CATALOGO, CLIENTES

from mesa_pedidos.adapters.servidor_mcp import crear_servidor

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_el_cliente_descubre_las_tools_y_como_usarlas():
    async with Client(crear_servidor(CATALOGO, CLIENTES)) as cliente:
        tools = (await cliente.list_tools()).tools

    assert {tool.name: tool.input_schema["required"] for tool in tools} == {
        "consultar_producto": ["sku"],
        "verificar_credito": ["cuit", "monto_neto"],
    }
    for tool in tools:
        entradas = tool.input_schema["properties"]
        assert list(entradas) == tool.input_schema["required"]
        assert all(entrada["description"] for entrada in entradas.values())
        assert tool.description
        assert tool.annotations.read_only_hint is True


async def test_un_sku_conocido_devuelve_los_datos_del_producto():
    async with Client(crear_servidor(CATALOGO, CLIENTES)) as cliente:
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
    async with Client(crear_servidor(CATALOGO, CLIENTES)) as cliente:
        resultado = await cliente.call_tool("consultar_producto", {"sku": "HE-4331"})

    assert resultado.is_error is False
    assert resultado.structured_content["encontrado"] is False
    assert resultado.structured_content["sugerencias"] == ["HE-4330"]


@pytest.mark.parametrize(("monto_neto", "alcanza"), [(600_000, True), (600_001, False)])
async def test_un_cuit_conocido_devuelve_la_cuenta_y_si_el_monto_entra(monto_neto, alcanza):
    async with Client(crear_servidor(CATALOGO, CLIENTES)) as cliente:
        resultado = await cliente.call_tool(
            "verificar_credito", {"cuit": "30-00000000-0", "monto_neto": monto_neto}
        )

    assert resultado.is_error is False
    assert resultado.structured_content == {
        "encontrado": True,
        "cuit": "30-00000000-0",
        "razon_social": "Cliente de prueba",
        "provincia": "Córdoba",
        "localidad": "Córdoba",
        "condicion_iva": "Responsable Inscripto",
        "categoria": "A",
        "limite_credito": 1_000_000.0,
        "saldo_actual": 400_000.0,
        "dias_plazo": 30,
        "descuento_habitual": 10.0,
        "estado": "activo",
        "mora_dias": 0,
        "credito_disponible": 600_000.0,
        "monto_neto": monto_neto,
        "alcanza_credito": alcanza,
    }


async def test_un_cuit_que_no_es_cliente_no_es_un_error():
    async with Client(crear_servidor(CATALOGO, CLIENTES)) as cliente:
        resultado = await cliente.call_tool(
            "verificar_credito", {"cuit": "20-00000000-0", "monto_neto": 0}
        )

    assert resultado.is_error is False
    assert resultado.structured_content["encontrado"] is False


@pytest.mark.parametrize(
    ("tool", "entrada", "campo"),
    [
        pytest.param("consultar_producto", {"sku": ""}, "sku", id="sku vacío"),
        pytest.param("consultar_producto", {"sku": "   "}, "sku", id="sku en blanco"),
        pytest.param("consultar_producto", {}, "sku", id="sin sku"),
        pytest.param(
            "verificar_credito", {"cuit": "30-123", "monto_neto": 0}, "cuit", id="cuit mal formado"
        ),
        pytest.param(
            "verificar_credito",
            {"cuit": "30-00000000-0", "monto_neto": -1},
            "monto_neto",
            id="monto negativo",
        ),
        pytest.param(
            "verificar_credito",
            {"cuit": "30-00000000-0", "monto_neto": "inf"},
            "monto_neto",
            id="monto infinito",
        ),
        pytest.param(
            "verificar_credito",
            {"cuit": "30-00000000-0", "monto": 600_001},
            "monto_neto",
            id="monto en lugar de monto_neto",
        ),
    ],
)
async def test_una_entrada_invalida_es_un_error_que_nombra_el_campo(tool, entrada, campo):
    async with Client(crear_servidor(CATALOGO, CLIENTES)) as cliente:
        resultado = await cliente.call_tool(tool, entrada)

    assert resultado.is_error is True
    assert campo in resultado.content[0].text
