"""Registrar un pedido confirmado. Los dos adaptadores tienen que cumplir el mismo contrato."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from falsos import PedidosEnMemoria

from mesa_pedidos.adapters.pedidos_sqlite import PedidosSqlite
from mesa_pedidos.application.registro import registrar_pedido
from mesa_pedidos.domain.modelos import PedidoConfirmado, Renglon

REFERENCIA = Path(__file__).parent / "datos" / "pedidos_bandeja.json"


def renglon(neto, iva):
    return Renglon(
        sku="AB-1020",
        nombre="Disco de corte",
        cantidad=1,
        precio_lista=neto,
        descuento=0.0,
        neto=neto,
        iva=iva,
        deposito="Cordoba",
    )


PEDIDO = PedidoConfirmado(
    mensaje_id="MSG-009",
    cuit="30-71455982-2",
    forma_pago="cuenta_corriente",
    renglones=[renglon(1000.0, 210.0), renglon(500.0, 52.5)],
    comentario="ok",
)


@pytest.fixture(params=["memoria", "sqlite"])
def pedidos(request, tmp_path):
    if request.param == "memoria":
        return PedidosEnMemoria()
    return PedidosSqlite(tmp_path / "pedidos.sqlite")


def test_los_totales_salen_de_los_renglones():
    assert (PEDIDO.neto, PEDIDO.iva, PEDIDO.total) == (1500.0, 262.5, 1762.5)


def test_los_totales_se_redondean_a_centavos():
    pedido = replace(PEDIDO, renglones=[renglon(0.1, 0.1), renglon(0.2, 0.2)])

    assert (pedido.neto, pedido.iva, pedido.total) == (0.3, 0.3, 0.6)


@pytest.mark.parametrize(
    "caso", json.loads(REFERENCIA.read_text("utf-8")), ids=lambda caso: caso["id"]
)
def test_los_totales_de_la_bandeja_coinciden_con_su_cotizacion(caso):
    validacion = caso["validacion"]
    pedido = replace(PEDIDO, renglones=[Renglon(**r) for r in validacion["renglones"]])

    assert pedido.neto == validacion["neto"]
    assert pedido.iva == validacion["iva"]
    assert pedido.total == validacion["total"]


def test_un_pedido_nuevo_queda_guardado(pedidos):
    registro = registrar_pedido(PEDIDO, pedidos)

    assert registro.nuevo
    assert pedidos.buscar("MSG-009").total == 1762.5
    assert pedidos.buscar("MSG-010") is None


def test_registrar_dos_veces_el_mismo_mensaje_deja_el_primero(pedidos):
    registrar_pedido(PEDIDO, pedidos)

    registro = registrar_pedido(replace(PEDIDO, renglones=[renglon(9.0, 1.0)]), pedidos)

    assert not registro.nuevo
    assert registro.pedido.total == 1762.5
    assert pedidos.buscar("MSG-009").total == 1762.5
