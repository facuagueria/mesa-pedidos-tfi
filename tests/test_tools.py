"""El contrato de las tools: qué reciben, qué rechazan y qué devuelven."""

import pytest
from pydantic import ValidationError
from test_consultas import CATALOGO, CLIENTES

from mesa_pedidos.adapters.tools import crear_consultar_producto, crear_verificar_credito

consultar_producto = crear_consultar_producto(CATALOGO)
verificar_credito = crear_verificar_credito(CLIENTES)


def test_las_tools_exponen_su_nombre_y_su_esquema():
    assert consultar_producto.name == "consultar_producto"
    assert set(consultar_producto.args) == {"sku"}
    assert verificar_credito.name == "verificar_credito"
    assert set(verificar_credito.args) == {"cuit", "monto_neto"}


def test_las_tools_devuelven_los_datos_del_caso_de_uso():
    assert consultar_producto.invoke({"sku": "HE-4330"})["precio_lista"] == 100.0

    credito = verificar_credito.invoke({"cuit": "30-00000000-0", "monto_neto": 600_001})
    assert credito["alcanza_credito"] is False


def test_un_monto_negativo_se_rechaza():
    with pytest.raises(ValidationError):
        verificar_credito.invoke({"cuit": "30-00000000-0", "monto_neto": -1})
