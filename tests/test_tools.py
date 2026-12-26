"""El contrato de las tools: qué reciben, qué rechazan y qué devuelven."""

import pytest
from falsos import PedidosEnMemoria
from pydantic import ValidationError
from test_consultas import CATALOGO, CLIENTES

from mesa_pedidos.adapters.tools import (
    crear_consultar_producto,
    crear_registrar_pedido,
    crear_verificar_credito,
)

consultar_producto = crear_consultar_producto(CATALOGO)
verificar_credito = crear_verificar_credito(CLIENTES)

RENGLON = {
    "sku": "AB-1020",
    "nombre": "Disco de corte",
    "cantidad": 2,
    "precio_lista": 500.0,
    "descuento": 0.0,
    "neto": 1000.0,
    "iva": 210.0,
    "deposito": "Cordoba",
}
PEDIDO = {
    "mensaje_id": "MSG-009",
    "cuit": "30-71455982-2",
    "forma_pago": "cuenta_corriente",
    "renglones": [RENGLON],
}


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


def test_registrar_pedido_guarda_y_calcula_el_total():
    pedidos = PedidosEnMemoria()

    respuesta = crear_registrar_pedido(pedidos).invoke(PEDIDO)

    assert respuesta == {
        "mensaje_id": "MSG-009",
        "nuevo": True,
        "neto": 1000.0,
        "iva": 210.0,
        "total": 1210.0,
    }
    assert pedidos.buscar("MSG-009").renglones[0].cantidad == 2


@pytest.mark.parametrize(
    "cambio",
    [
        {"mensaje_id": ""},
        {"cuit": "123"},
        {"forma_pago": "bitcoin"},
        {"renglones": []},
        {"renglones": [RENGLON | {"cantidad": 0}]},
        {"renglones": [RENGLON | {"neto": -1}]},
        {"renglones": [RENGLON | {"descuento": 101}]},
        {"total": 1},
    ],
    ids=lambda cambio: str(cambio)[:40],
)
def test_registrar_pedido_rechaza_entradas_invalidas_sin_guardar(cambio):
    pedidos = PedidosEnMemoria()

    with pytest.raises(ValidationError):
        crear_registrar_pedido(pedidos).invoke(PEDIDO | cambio)

    assert pedidos.buscar("MSG-009") is None
