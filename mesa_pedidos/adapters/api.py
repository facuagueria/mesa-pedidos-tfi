"""La API HTTP del sistema."""

from collections.abc import Callable
from datetime import date
from threading import Lock
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, StateSnapshot
from pydantic import BaseModel, ConfigDict, Field

from mesa_pedidos.adapters.diferidos import FaltaClave
from mesa_pedidos.adapters.grafo import es_error_transitorio
from mesa_pedidos.adapters.nodos import RespuestaHumana
from mesa_pedidos.application.modelos import Cita
from mesa_pedidos.domain.modelos import PATRON_CUIT, FormaPago, PedidoConfirmado, Renglon


class Mensaje(BaseModel):
    """Los mismos campos que una línea de bandeja.jsonl. El `id` va en la URL."""

    model_config = ConfigDict(extra="forbid")

    id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
    cuit: Annotated[str, Field(pattern=PATRON_CUIT)]
    texto: Annotated[str, Field(pattern=r"\S")]
    fecha: date | None = None
    canal: str | None = None
    remitente: str | None = None


class Respuesta(BaseModel):
    """Sin `razonamiento`, que es un borrador interno del LLM."""

    respuesta: str
    citas: list[Cita]
    contexto_suficiente: bool


class EstadoMensaje(BaseModel):
    id: str
    estado: Literal[
        "incompleto", "esperando_aprobacion", "respondido", "confirmado", "rechazado", "derivado"
    ]
    aprobacion: dict | None
    respuesta: Respuesta | None
    log: list[str]


class PedidoGuardado(BaseModel):
    """Incluye los totales, que en `PedidoConfirmado` son propiedades y no campos."""

    model_config = ConfigDict(from_attributes=True)

    mensaje_id: str
    cuit: str
    forma_pago: FormaPago
    renglones: list[Renglon]
    comentario: str
    neto: float
    iva: float
    total: float


def describir(foto: StateSnapshot) -> EstadoMensaje:
    valores = foto.values
    if foto.interrupts:
        estado, aprobacion = "esperando_aprobacion", foto.interrupts[0].value
    else:
        estado, aprobacion = valores.get("resultado", "incompleto"), None
    return EstadoMensaje(
        id=valores["mensaje"]["id"],
        estado=estado,
        aprobacion=aprobacion,
        respuesta=valores.get("respuesta"),
        log=valores["log"],
    )


def crear_app(
    grafo: CompiledStateGraph,
    buscar_pedido: Callable[[str], PedidoConfirmado | None],
    clave_configurada: bool,
) -> FastAPI:
    """Recibe solo la lectura de los pedidos: para guardar uno hay que pasar por el grafo."""
    app = FastAPI(title="mesa-pedidos")
    candados: dict[str, Lock] = {}

    @app.get("/health")
    def health() -> dict[str, str | bool]:
        """Informa si hay clave de Gemini, nunca cuál es."""
        return {"estado": "ok", "clave_configurada": clave_configurada}

    @app.post("/mensajes")
    def enviar_mensaje(mensaje: Mensaje) -> EstadoMensaje:
        """Procesa el mensaje. Reenviarlo igual retoma lo que falte, sin repetir lo hecho."""
        datos = mensaje.model_dump(mode="json", exclude_none=True)
        configuracion = _configuracion(mensaje.id)
        with candados.setdefault(mensaje.id, Lock()):
            foto = grafo.get_state(configuracion)
            if not foto.values:
                _correr(grafo, {"mensaje": datos, "log": []}, configuracion)
            elif foto.values["mensaje"] != datos:
                raise HTTPException(409, f"Ya existe otro mensaje con el id {mensaje.id}.")
            elif describir(foto).estado == "incompleto":
                _correr(grafo, None, configuracion)
            return describir(grafo.get_state(configuracion))

    @app.get("/mensajes/{mensaje_id}")
    def ver_mensaje(mensaje_id: str) -> EstadoMensaje:
        foto = grafo.get_state(_configuracion(mensaje_id))
        if not foto.values:
            raise HTTPException(404, f"No existe el mensaje {mensaje_id}.")
        return describir(foto)

    @app.post("/mensajes/{mensaje_id}/decision")
    def decidir(mensaje_id: str, decision: RespuestaHumana) -> EstadoMensaje:
        """Aprueba o rechaza un pedido en espera. Repetir la decisión termina lo que falte."""
        configuracion = _configuracion(mensaje_id)
        with candados.setdefault(mensaje_id, Lock()):
            foto = grafo.get_state(configuracion)
            if not foto.values:
                raise HTTPException(404, f"No existe el mensaje {mensaje_id}.")
            estado = describir(foto).estado
            tomada = foto.values.get("decision_humana")
            if estado == "esperando_aprobacion":
                grafo.invoke(Command(resume=decision.model_dump()), configuracion)
            elif tomada is None:
                raise HTTPException(
                    409, f"El mensaje {mensaje_id} no espera aprobación: su estado es {estado}."
                )
            elif tomada["aprobado"] != decision.aprobado:
                vigente = "aprobado" if tomada["aprobado"] else "rechazado"
                raise HTTPException(409, f"El pedido {mensaje_id} ya fue {vigente}.")
            elif estado == "incompleto":
                grafo.invoke(None, configuracion)
            return describir(grafo.get_state(configuracion))

    @app.get("/pedidos/{mensaje_id}")
    def ver_pedido(mensaje_id: str) -> PedidoGuardado:
        pedido = buscar_pedido(mensaje_id)
        if pedido is None:
            raise HTTPException(404, f"No hay un pedido guardado del mensaje {mensaje_id}.")
        return PedidoGuardado.model_validate(pedido)

    return app


def _configuracion(mensaje_id: str) -> dict:
    return {"configurable": {"thread_id": mensaje_id}}


def _correr(grafo: CompiledStateGraph, entrada: dict | None, configuracion: dict) -> None:
    try:
        grafo.invoke(entrada, configuracion)
        return
    except FaltaClave as error:
        motivo = str(error)
    except Exception as error:
        if not es_error_transitorio(error):
            raise
        motivo = "Gemini no está disponible o se agotó la cuota."
    raise HTTPException(503, f"{motivo} Reenviá el mismo mensaje para seguir desde donde se cortó.")
