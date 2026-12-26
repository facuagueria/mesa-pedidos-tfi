"""Lo que solo se puede probar con un archivo real: que dure y que aguante escrituras a la vez."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace

import pytest
from test_registro import PEDIDO

from mesa_pedidos.adapters.pedidos_sqlite import PedidosSqlite


def contar_filas(ruta):
    with closing(sqlite3.connect(ruta)) as conexion:
        return conexion.execute("SELECT COUNT(*) FROM pedidos").fetchone()[0]


def test_el_pedido_se_lee_completo_desde_otra_instancia(tmp_path):
    ruta = tmp_path / "artefactos" / "pedidos.sqlite"
    PedidosSqlite(ruta).guardar(PEDIDO)

    assert PedidosSqlite(ruta).buscar("MSG-009") == PEDIDO


def test_escrituras_simultaneas_del_mismo_mensaje_dejan_una_fila(tmp_path):
    ruta = tmp_path / "pedidos.sqlite"
    pedidos = PedidosSqlite(ruta)

    with ThreadPoolExecutor(max_workers=8) as hilos:
        resultados = list(hilos.map(pedidos.guardar, [PEDIDO] * 8))

    assert resultados.count(True) == 1
    assert contar_filas(ruta) == 1


def test_mensajes_distintos_dejan_filas_distintas(tmp_path):
    ruta = tmp_path / "pedidos.sqlite"
    pedidos = PedidosSqlite(ruta)

    assert pedidos.guardar(PEDIDO)
    assert pedidos.guardar(replace(PEDIDO, mensaje_id="MSG-010"))
    assert contar_filas(ruta) == 2


def test_un_dato_faltante_da_error_y_no_pasa_por_repetido(tmp_path):
    ruta = tmp_path / "pedidos.sqlite"

    with pytest.raises(sqlite3.IntegrityError):
        PedidosSqlite(ruta).guardar(replace(PEDIDO, cuit=None))
    assert contar_filas(ruta) == 0
