import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from armado import armar_grafo
from falsos import LLMFalso, RetrieverFalso
from fastapi.testclient import TestClient
from test_grafo import pedido
from test_pedidos_sqlite import contar_filas

from mesa_pedidos import config
from mesa_pedidos.adapters import grafo
from mesa_pedidos.adapters.api import crear_app
from mesa_pedidos.adapters.pedidos_sqlite import PedidosSqlite
from mesa_pedidos.application.modelos import Cita, Clasificacion, RespuestaConsulta

MENSAJE = {"id": "MSG-1", "cuit": "30-71455982-2", "texto": "Mandame 100 discos AB-1020"}
PEDIDO = (Clasificacion(intencion="pedido", motivo=""), pedido(("AB-1020", 100)))


class LLMQueCuenta(LLMFalso):
    """Cuenta los mensajes que clasifica y tarda lo suficiente para que dos envíos se crucen."""

    clasificados = 0

    def clasificar(self, texto):
        self.clasificados += 1
        time.sleep(0.3)
        return super().clasificar(texto)


class LLMSinCuota:
    def clasificar(self, texto):
        raise RuntimeError("429 RESOURCE_EXHAUSTED: detalle interno del proveedor")


def abrir_api(llm):
    """Una API nueva sobre los mismos archivos, como si se reiniciara el servidor."""
    checkpointer = config.abrir_checkpointer()
    pedidos = PedidosSqlite(config.PEDIDOS_DB)
    return TestClient(
        crear_app(armar_grafo(llm, RetrieverFalso(), checkpointer, pedidos), clave_configurada=True)
    )


def test_health_responde_sin_clave(sin_clave, artefactos):
    respuesta = TestClient(config.crear_api()).get("/health")

    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "ok", "clave_configurada": False}


def test_health_informa_que_hay_clave_sin_mostrarla(monkeypatch, artefactos):
    monkeypatch.setenv("GOOGLE_API_KEY", "clave-secreta")

    respuesta = TestClient(config.crear_api()).get("/health")

    assert respuesta.status_code == 200
    assert respuesta.json()["clave_configurada"] is True
    assert "clave-secreta" not in respuesta.text


def test_un_pedido_queda_esperando_sin_guardarse(artefactos):
    api = abrir_api(LLMFalso(*PEDIDO))

    respuesta = api.post("/mensajes", json=MENSAJE)

    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "esperando_aprobacion"
    assert respuesta.json()["aprobacion"]["total"] == 346_060
    assert api.get("/mensajes/MSG-1").json() == respuesta.json()
    assert contar_filas(config.PEDIDOS_DB) == 0


def test_una_consulta_devuelve_la_respuesta_sin_el_razonamiento(artefactos):
    llm = LLMFalso(
        Clasificacion(intencion="consulta", motivo=""),
        RespuestaConsulta(
            razonamiento="borrador",
            respuesta="$175.000",
            citas=[Cita(documento="logistica.pdf", pagina=1)],
            contexto_suficiente=True,
        ),
    )

    cuerpo = abrir_api(llm).post("/mensajes", json=MENSAJE).json()

    assert cuerpo["estado"] == "respondido"
    assert cuerpo["aprobacion"] is None
    assert cuerpo["respuesta"] == {
        "respuesta": "$175.000",
        "citas": [{"documento": "logistica.pdf", "pagina": 1}],
        "contexto_suficiente": True,
    }


def test_reenviar_el_mismo_mensaje_no_vuelve_a_llamar_al_llm(artefactos):
    llm = LLMQueCuenta(*PEDIDO)
    api = abrir_api(llm)
    primera = api.post("/mensajes", json=MENSAJE)

    segunda = api.post("/mensajes", json=MENSAJE)

    assert (segunda.status_code, segunda.json()) == (200, primera.json())
    assert llm.clasificados == 1


def test_otro_mensaje_con_el_mismo_id_se_rechaza_y_queda_el_primero(artefactos):
    api = abrir_api(LLMFalso(*PEDIDO))
    primera = api.post("/mensajes", json=MENSAJE)

    segunda = api.post("/mensajes", json=MENSAJE | {"texto": "Mandame 200"})

    assert segunda.status_code == 409
    assert api.get("/mensajes/MSG-1").json() == primera.json()
    assert api.post("/mensajes", json=MENSAJE).status_code == 200


def test_sin_clave_el_mensaje_queda_incompleto_y_se_completa_al_reenviarlo(sin_clave, artefactos):
    api = TestClient(config.crear_api())

    respuesta = api.post("/mensajes", json=MENSAJE)

    assert respuesta.status_code == 503
    assert "GOOGLE_API_KEY" in respuesta.json()["detail"]
    assert api.get("/mensajes/MSG-1").json()["estado"] == "incompleto"

    completado = abrir_api(LLMFalso(*PEDIDO)).post("/mensajes", json=MENSAJE)

    assert completado.json()["estado"] == "esperando_aprobacion"
    assert [linea.split(":")[0] for linea in completado.json()["log"]] == [
        "cargar_cliente",
        "clasificar",
        "extraer_pedido",
        "validar_pedido",
    ]


def test_un_error_pasajero_da_503_sin_mostrar_el_detalle_del_proveedor(artefactos, monkeypatch):
    sin_espera = grafo.REINTENTOS_LLM._replace(initial_interval=0, jitter=False)
    monkeypatch.setattr(grafo, "REINTENTOS_LLM", sin_espera)

    respuesta = abrir_api(LLMSinCuota()).post("/mensajes", json=MENSAJE)

    assert respuesta.status_code == 503
    assert "Reenviá" in respuesta.json()["detail"]
    assert "RESOURCE_EXHAUSTED" not in respuesta.text
    assert "detalle interno" not in respuesta.text


def test_un_mensaje_que_no_existe_da_404(artefactos):
    assert abrir_api(LLMFalso()).get("/mensajes/MSG-404").status_code == 404


@pytest.mark.parametrize(
    "cambio",
    [{"cuit": "123"}, {"texto": " \n"}, {"id": "MSG/1"}, {"prioridad": "alta"}],
    ids=["cuit", "texto", "id", "campo_desconocido"],
)
def test_un_mensaje_invalido_se_rechaza(cambio, artefactos):
    respuesta = abrir_api(LLMFalso(*PEDIDO)).post("/mensajes", json=MENSAJE | cambio)

    assert respuesta.status_code == 422


def test_dos_envios_simultaneos_se_procesan_una_sola_vez(artefactos):
    llm = LLMQueCuenta(*PEDIDO)
    api = abrir_api(llm)

    with ThreadPoolExecutor(max_workers=2) as hilos:
        primera, segunda = hilos.map(lambda _: api.post("/mensajes", json=MENSAJE), range(2))

    assert primera.json() == segunda.json()
    assert primera.json()["estado"] == "esperando_aprobacion"
    assert llm.clasificados == 1


def test_una_linea_de_la_bandeja_se_acepta_tal_cual(artefactos):
    mensaje = json.loads(config.BANDEJA_JSONL.read_text(encoding="utf-8").splitlines()[0])
    api = abrir_api(LLMFalso(Clasificacion(intencion="derivar", motivo="")))

    respuesta = api.post("/mensajes", json=mensaje)

    assert respuesta.status_code == 200
    assert (respuesta.json()["id"], respuesta.json()["estado"]) == ("MSG-001", "derivado")
