import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from armado import armar_grafo
from falsos import LLMFalso, RetrieverFalso
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langgraph.checkpoint.sqlite import SqliteSaver
from test_grafo import pedido
from test_pedidos_sqlite import contar_filas
from test_registrar_pedido import SeCortaDespuesDeGuardar

from mesa_pedidos import config
from mesa_pedidos.adapters import grafo
from mesa_pedidos.adapters.api import crear_app
from mesa_pedidos.adapters.diferidos import LLMDiferido
from mesa_pedidos.adapters.pedidos_sqlite import PedidosSqlite
from mesa_pedidos.application.modelos import Cita, Clasificacion, RespuestaConsulta

MENSAJE = {"id": "MSG-1", "cuit": "30-71455982-2", "texto": "Mandame 100 discos AB-1020"}
PEDIDO = (Clasificacion(intencion="pedido", motivo=""), pedido(("AB-1020", 100)))
CONSULTA = (
    Clasificacion(intencion="consulta", motivo=""),
    RespuestaConsulta(
        razonamiento="borrador",
        respuesta="$175.000",
        citas=[Cita(documento="logistica.pdf", pagina=1)],
        contexto_suficiente=True,
    ),
)
APROBAR = {"aprobado": True, "comentario": "dale"}
RECHAZAR = {"aprobado": False, "comentario": "sin cupo"}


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


def abrir_api(llm, envolver=lambda pedidos: pedidos):
    """Una API nueva sobre los mismos archivos, como si se reiniciara el servidor."""
    pedidos = PedidosSqlite(config.PEDIDOS_DB)
    grafo = armar_grafo(llm, RetrieverFalso(), config.abrir_checkpointer(), envolver(pedidos))
    return TestClient(crear_app(grafo, pedidos.buscar, clave_configurada=True))


def api_con_pedido_en_espera(**opciones):
    api = abrir_api(LLMFalso(*PEDIDO), **opciones)
    assert api.post("/mensajes", json=MENSAJE).json()["estado"] == "esperando_aprobacion"
    return api


def decidir(api, decision):
    return api.post("/mensajes/MSG-1/decision", json=decision)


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
    cuerpo = abrir_api(LLMFalso(*CONSULTA)).post("/mensajes", json=MENSAJE).json()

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


def test_aprobar_guarda_el_pedido_que_vio_la_persona(artefactos):
    api = api_con_pedido_en_espera()
    visto = api.get("/mensajes/MSG-1").json()["aprobacion"]
    assert contar_filas(config.PEDIDOS_DB) == 0

    respuesta = decidir(api, APROBAR)

    assert (respuesta.status_code, respuesta.json()["estado"]) == (200, "confirmado")
    assert contar_filas(config.PEDIDOS_DB) == 1
    guardado = api.get("/pedidos/MSG-1")
    assert guardado.status_code == 200
    assert guardado.json() == {
        "mensaje_id": "MSG-1",
        "cuit": "30-71455982-2",
        "forma_pago": "cuenta_corriente",
        "renglones": visto["renglones"],
        "comentario": "dale",
        "neto": 286_000,
        "iva": 60_060,
        "total": 346_060,
    }
    assert visto["total"] == 346_060


def test_rechazar_no_guarda_nada(artefactos):
    api = api_con_pedido_en_espera()

    respuesta = decidir(api, RECHAZAR)

    assert (respuesta.status_code, respuesta.json()["estado"]) == (200, "rechazado")
    assert contar_filas(config.PEDIDOS_DB) == 0
    assert api.get("/pedidos/MSG-1").status_code == 404


@pytest.mark.parametrize(
    "decision",
    [{"aprobado": "no"}, {"comentario": "dale"}, {"aprobado": True, "comentarios": "dale"}],
    ids=["aprobado_no_es_booleano", "falta_aprobado", "campo_desconocido"],
)
def test_una_decision_invalida_se_rechaza_y_el_pedido_sigue_esperando(decision, artefactos):
    api = api_con_pedido_en_espera()

    assert decidir(api, decision).status_code == 422

    assert contar_filas(config.PEDIDOS_DB) == 0
    assert api.get("/mensajes/MSG-1").json()["estado"] == "esperando_aprobacion"


def test_decidir_sobre_un_mensaje_que_no_existe_da_404(artefactos):
    assert decidir(abrir_api(LLMFalso()), APROBAR).status_code == 404


@pytest.mark.parametrize(
    ("llm", "cambio", "estado"),
    [
        (LLMFalso(*CONSULTA), {}, "respondido"),
        (LLMFalso(Clasificacion(intencion="derivar", motivo="")), {}, "derivado"),
        (LLMFalso(*PEDIDO), {"cuit": "30-71788450-3"}, "rechazado"),
        (LLMDiferido(config.crear_llm), {}, "incompleto"),
    ],
    ids=["consulta", "derivado", "rechazado_por_las_reglas", "incompleto"],
)
def test_no_se_puede_aprobar_lo_que_no_espera(llm, cambio, estado, sin_clave, artefactos):
    api = abrir_api(llm)
    api.post("/mensajes", json=MENSAJE | cambio)

    respuesta = decidir(api, APROBAR)

    assert respuesta.status_code == 409
    assert estado in respuesta.json()["detail"]
    assert api.get("/mensajes/MSG-1").json()["estado"] == estado
    assert contar_filas(config.PEDIDOS_DB) == 0


def test_aprobar_dos_veces_deja_un_pedido_con_el_primer_comentario(artefactos):
    api = api_con_pedido_en_espera()
    primera = decidir(api, APROBAR)

    segunda = decidir(api, APROBAR | {"comentario": "otra vez"})

    assert (segunda.status_code, segunda.json()) == (200, primera.json())
    assert contar_filas(config.PEDIDOS_DB) == 1
    assert api.get("/pedidos/MSG-1").json()["comentario"] == "dale"


@pytest.mark.parametrize(
    ("primera", "segunda", "vigente", "filas"),
    [(APROBAR, RECHAZAR, "aprobado", 1), (RECHAZAR, APROBAR, "rechazado", 0)],
    ids=["aprobar_y_rechazar", "rechazar_y_aprobar"],
)
def test_la_decision_contraria_se_rechaza(primera, segunda, vigente, filas, artefactos):
    api = api_con_pedido_en_espera()
    decidido = decidir(api, primera).json()

    respuesta = decidir(api, segunda)

    assert respuesta.status_code == 409
    assert vigente in respuesta.json()["detail"]
    assert api.get("/mensajes/MSG-1").json() == decidido
    assert contar_filas(config.PEDIDOS_DB) == filas


def test_aprobar_y_rechazar_a_la_vez_deja_una_sola_decision(artefactos, monkeypatch):
    api = api_con_pedido_en_espera()
    leer = SqliteSaver.get_tuple

    def leer_lento(self, configuracion):
        """Tarda después de leer, así sin candado las dos decisiones verían el pedido en espera."""
        leido = leer(self, configuracion)
        time.sleep(0.2)
        return leido

    monkeypatch.setattr(SqliteSaver, "get_tuple", leer_lento)

    with ThreadPoolExecutor(max_workers=2) as hilos:
        aprobar, rechazar = hilos.map(lambda d: decidir(api, d), [APROBAR, RECHAZAR])

    assert sorted([aprobar.status_code, rechazar.status_code]) == [200, 409]
    gano_aprobar = aprobar.status_code == 200
    assert contar_filas(config.PEDIDOS_DB) == (1 if gano_aprobar else 0)
    estado = api.get("/mensajes/MSG-1").json()["estado"]
    assert estado == ("confirmado" if gano_aprobar else "rechazado")


def test_un_pedido_en_espera_se_aprueba_sin_clave_despues_de_reiniciar(sin_clave, artefactos):
    en_espera = api_con_pedido_en_espera().get("/mensajes/MSG-1").json()

    reiniciada = TestClient(config.crear_api())

    assert reiniciada.get("/mensajes/MSG-1").json() == en_espera
    assert decidir(reiniciada, APROBAR).json()["estado"] == "confirmado"
    assert reiniciada.get("/pedidos/MSG-1").json()["total"] == 346_060


def test_si_se_corta_al_guardar_repetir_la_decision_termina_sin_duplicar(artefactos):
    api = api_con_pedido_en_espera(envolver=SeCortaDespuesDeGuardar)
    with pytest.raises(ConnectionError):
        decidir(api, APROBAR)
    assert api.get("/mensajes/MSG-1").json()["estado"] == "incompleto"

    reiniciada = abrir_api(LLMFalso())

    assert decidir(reiniciada, RECHAZAR).status_code == 409
    assert decidir(reiniciada, APROBAR).json()["estado"] == "confirmado"
    assert contar_filas(config.PEDIDOS_DB) == 1


def test_la_api_solo_tiene_las_rutas_esperadas(artefactos):
    def rutas(app):
        return {(metodo, ruta.path) for ruta in app.routes for metodo in ruta.methods}

    assert rutas(config.crear_api()) - rutas(FastAPI()) == {
        ("GET", "/health"),
        ("POST", "/mensajes"),
        ("GET", "/mensajes/{mensaje_id}"),
        ("POST", "/mensajes/{mensaje_id}/decision"),
        ("GET", "/pedidos/{mensaje_id}"),
    }
