"""El grafo con archivos SQLite reales: nada se guarda sin que una persona lo apruebe."""

import sqlite3
from contextlib import closing

import pytest
from armado import armar_grafo
from falsos import LLMFalso, RetrieverFalso
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from test_grafo import CONFIG, mensaje, pedido
from test_pedidos_sqlite import contar_filas

from mesa_pedidos.adapters.pedidos_sqlite import PedidosSqlite
from mesa_pedidos.application.modelos import Clasificacion

APROBAR = Command(resume={"aprobado": True, "comentario": "ok"})
RECHAZAR = Command(resume={"aprobado": False, "comentario": "no"})
CUIT = "30-71455982-2"


class SeCortaDespuesDeGuardar:
    def __init__(self, pedidos):
        self.pedidos = pedidos

    def guardar(self, pedido):
        self.pedidos.guardar(pedido)
        raise ConnectionError("se cortó")


@pytest.fixture
def base(tmp_path):
    return tmp_path / "pedidos.sqlite"


@pytest.fixture
def checkpointer(tmp_path):
    ruta = tmp_path / "checkpoints.sqlite"
    with closing(sqlite3.connect(ruta, check_same_thread=False)) as conexion:
        yield SqliteSaver(conexion)


def armar(checkpointer, pedidos, cantidad=100):
    llm = LLMFalso(Clasificacion(intencion="pedido", motivo=""), pedido(("AB-1020", cantidad)))
    return armar_grafo(llm, RetrieverFalso(), checkpointer, pedidos)


@pytest.mark.parametrize(("respuesta", "filas"), [(APROBAR, 1), (RECHAZAR, 0)])
def test_solo_se_guarda_si_una_persona_aprueba(respuesta, filas, base, checkpointer):
    grafo = armar(checkpointer, PedidosSqlite(base))

    grafo.invoke(mensaje(CUIT), CONFIG)
    assert contar_filas(base) == 0

    grafo.invoke(respuesta, CONFIG)
    assert contar_filas(base) == filas


def test_se_guarda_lo_que_la_persona_vio(base, checkpointer):
    pedidos = PedidosSqlite(base)
    grafo = armar(checkpointer, pedidos)
    grafo.invoke(mensaje(CUIT), CONFIG)
    visto = grafo.get_state(CONFIG).interrupts[0].value

    grafo.invoke(APROBAR, CONFIG)

    guardado = pedidos.buscar("TEST")
    assert (guardado.cuit, guardado.comentario) == (CUIT, "ok")
    assert [(r.sku, r.cantidad) for r in guardado.renglones] == [("AB-1020", 100)]
    assert guardado.total == visto["total"] == 346_060


def test_retomar_dos_veces_no_duplica(base, checkpointer):
    grafo = armar(checkpointer, PedidosSqlite(base))
    grafo.invoke(mensaje(CUIT), CONFIG)

    grafo.invoke(APROBAR, CONFIG)
    grafo.invoke(APROBAR, CONFIG)

    assert contar_filas(base) == 1


def test_si_se_corta_despues_de_guardar_el_reintento_no_duplica(base, checkpointer):
    pedidos = PedidosSqlite(base)
    grafo = armar(checkpointer, SeCortaDespuesDeGuardar(pedidos))
    grafo.invoke(mensaje(CUIT), CONFIG)
    with pytest.raises(ConnectionError):
        grafo.invoke(APROBAR, CONFIG)
    assert contar_filas(base) == 1

    final = armar(checkpointer, pedidos).invoke(None, CONFIG)

    assert final["resultado"] == "confirmado"
    assert contar_filas(base) == 1


def test_reprocesar_un_mensaje_registrado_deja_el_primero_y_avisa(base, checkpointer):
    pedidos = PedidosSqlite(base)
    grafo = armar(checkpointer, pedidos)
    grafo.invoke(mensaje(CUIT), CONFIG)
    grafo.invoke(APROBAR, CONFIG)
    checkpointer.delete_thread("TEST")

    grafo = armar(checkpointer, pedidos, cantidad=200)
    grafo.invoke(mensaje(CUIT), CONFIG)
    final = grafo.invoke(APROBAR, CONFIG)

    assert final["log"][-1] == "confirmar_pedido: ya estaba registrado con un total de $346.060"
    assert contar_filas(base) == 1
    assert pedidos.buscar("TEST").total == 346_060
