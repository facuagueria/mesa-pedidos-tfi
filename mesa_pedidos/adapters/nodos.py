"""Los nueve nodos del grafo y sus tres routers (Clase 7).

Un nodo recibe el estado y devuelve un dict con SOLO los campos que cambió; no
llama al nodo siguiente. Un router lee el estado y devuelve un string: no decide
nada de negocio, traduce una decisión que ya tomó un nodo.

Los nodos reciben como argumento lo que usan (LLM, retriever, datos y tools), así los
tests pueden pasar unos falsos. `grafo.py` se los inyecta con `functools.partial`.
"""

from dataclasses import asdict, fields

from langchain_core.tools import BaseTool
from langgraph.types import interrupt
from pydantic import BaseModel, ConfigDict, StrictBool

from mesa_pedidos.adapters.estado import EstadoPedido
from mesa_pedidos.application.puertos import ClientesPort, LLMPort, RetrieverPort
from mesa_pedidos.application.respuestas import responder_pregunta
from mesa_pedidos.domain.modelos import (
    Cliente,
    Linea,
    Pedido,
    Producto,
    SkuDesconocido,
    normalizar_cuit,
)
from mesa_pedidos.domain.validacion import pesos, validar

# --- Entrada y clasificación -------------------------------------------------------


def cargar_cliente(estado: EstadoPedido, clientes: ClientesPort) -> dict:
    """Resuelve el CUIT del mensaje contra los clientes registrados."""
    cuit = estado["mensaje"]["cuit"]
    cliente = clientes.buscar(normalizar_cuit(cuit))
    if cliente is None:
        return {"cliente": None, "log": [f"cargar_cliente: el CUIT {cuit} no es cliente"]}
    return {"cliente": asdict(cliente), "log": [f"cargar_cliente: {cliente.razon_social}"]}


def clasificar(estado: EstadoPedido, llm: LLMPort) -> dict:
    clasificacion = llm.clasificar(estado["mensaje"]["texto"])
    return {
        "intencion": clasificacion.intencion,
        "motivo_clasificacion": clasificacion.motivo,
        "log": [f"clasificar: {clasificacion.intencion} ({clasificacion.motivo})"],
    }


def ruta_por_intencion(estado: EstadoPedido) -> str:
    return estado["intencion"]


# --- Rama consulta -----------------------------------------------------------------


def describir_cliente(cliente: dict | None) -> str:
    """Los datos del cliente que ayudan a responder (la zona de flete sale de la provincia)."""
    if cliente is None:
        return "No es un cliente registrado."
    return (
        f"{cliente['razon_social']}, {cliente['localidad']} ({cliente['provincia']}), "
        f"categoría {cliente['categoria']}, {cliente['condicion_iva']}."
    )


def responder_consulta(estado: EstadoPedido, llm: LLMPort, retriever: RetrieverPort) -> dict:
    respuesta = responder_pregunta(
        estado["mensaje"]["texto"],
        retriever=retriever,
        llm=llm,
        datos_cliente=describir_cliente(estado.get("cliente")),
        # Sin la fecha, "¿sigue valiendo el presupuesto del 10/9?" no tiene respuesta
        fecha=estado["mensaje"].get("fecha", "No informada."),
    )
    citas = ", ".join(f"{c.documento} pág. {c.pagina}" for c in respuesta.citas) or "sin citas"
    return {
        "respuesta": asdict(respuesta),
        "resultado": "respondido",
        "log": [f"responder_consulta: {citas}"],
    }


# --- Rama pedido -------------------------------------------------------------------


def extraer_pedido(estado: EstadoPedido, llm: LLMPort) -> dict:
    pedido = llm.extraer_pedido(estado["mensaje"]["texto"])
    items = ", ".join(f"{i.cantidad} x {i.sku}" for i in pedido.items)
    return {"pedido": asdict(pedido), "log": [f"extraer_pedido: {items}"]}


def validar_pedido(
    estado: EstadoPedido, consultar_producto: BaseTool, verificar_credito: BaseTool
) -> dict:
    """Busca los datos con las tools, le pide la decisión al dominio y la guarda. SIN LLM."""
    validacion = validar(
        _cliente(estado.get("cliente"), verificar_credito),
        _pedido(estado["pedido"], consultar_producto),
    )
    decision = validacion.decision
    alertas = [alerta.texto for alerta in validacion.alertas]
    datos = {"decision": decision, "alertas": alertas, "renglones": []}
    if validacion.cotizacion is None:
        return {"validacion": datos, "log": [f"validar_pedido: {decision} ({alertas[0]})"]}
    neto = pesos(validacion.cotizacion.neto)
    return {
        "validacion": datos | asdict(validacion.cotizacion),
        "log": [f"validar_pedido: {decision}, neto {neto}, {len(alertas)} alertas"],
    }


def _cliente(cliente: dict | None, verificar_credito: BaseTool) -> Cliente | None:
    if cliente is None:
        return None
    return _a_modelo(Cliente, verificar_credito.invoke({"cuit": cliente["cuit"]}))


def _pedido(pedido: dict, consultar_producto: BaseTool) -> Pedido:
    lineas, desconocidos = [], []
    for item in pedido["items"]:
        datos = consultar_producto.invoke({"sku": item["sku"]})
        if datos["encontrado"]:
            lineas.append(Linea(_a_modelo(Producto, datos), item["cantidad"]))
        else:
            desconocidos.append(SkuDesconocido(datos["sku"], datos["sugerencias"]))
    return Pedido(
        lineas=lineas,
        desconocidos=desconocidos,
        forma_pago=pedido["forma_pago"],
        plazo_dias=pedido.get("plazo_dias"),
        descuento_solicitado=pedido.get("descuento_solicitado"),
    )


def _a_modelo[T](modelo: type[T], datos: dict) -> T:
    """Arma un modelo del dominio con los campos que le corresponden de `datos`."""
    return modelo(**{campo.name: datos[campo.name] for campo in fields(modelo)})


def ruta_por_validacion(estado: EstadoPedido) -> str:
    """Un pedido que cumple las reglas también espera a una persona: confirmarlo lo guarda."""
    decision = estado["validacion"]["decision"]
    return "humano" if decision == "confirmar" else decision


# --- Aprobación humana -------------------------------------------------------------


class RespuestaHumana(BaseModel):
    """`StrictBool` solo acepta True o False: con `bool`, un "no" escrito contaba como sí."""

    model_config = ConfigDict(extra="forbid")

    aprobado: StrictBool
    comentario: str = ""


def aprobacion_humana(estado: EstadoPedido) -> dict:
    """Frena el grafo y espera la decisión de una persona (Clase 7).

    `interrupt()` guarda el payload en el checkpoint y el proceso TERMINA. Cuando
    alguien retoma con `Command(resume={"aprobado": ..., "comentario": ...})`, este
    nodo se vuelve a ejecutar desde el principio y `interrupt()` devuelve ese valor.
    Por eso antes del interrupt no hay efectos secundarios.

    Si la respuesta no cumple `RespuestaHumana`, sale un `ValidationError` y el pedido
    sigue esperando.
    """
    cliente = estado["cliente"]
    validacion = estado["validacion"]
    decision = interrupt(
        {
            "mensaje_id": estado["mensaje"]["id"],
            "razon_social": cliente["razon_social"],
            "cuit": cliente["cuit"],
            "categoria": cliente["categoria"],
            "mora_dias": cliente["mora_dias"],
            "credito_disponible": validacion["credito_disponible"],
            "neto": validacion["neto"],
            "total": validacion["total"],
            "forma_pago": validacion["forma_pago"],
            "alertas": validacion["alertas"],
            "renglones": validacion["renglones"],
            "pregunta": "¿Aprobás el pedido? Retomá con aprobado=True/False y un comentario.",
        },
        response_schema=RespuestaHumana,
    )
    resumen = "aprobado" if decision.aprobado else "rechazado"
    return {
        "decision_humana": decision.model_dump(),
        "log": [f"aprobacion_humana: {resumen} ({decision.comentario or 'sin comentario'})"],
    }


def ruta_post_aprobacion(estado: EstadoPedido) -> str:
    return "aprueba" if estado["decision_humana"]["aprobado"] else "rechaza"


# --- Hojas -------------------------------------------------------------------------


def confirmar_pedido(estado: EstadoPedido, registrar_pedido: BaseTool) -> dict:
    """Guarda el pedido con los mismos renglones que vio la persona al aprobarlo."""
    registro = registrar_pedido.invoke(
        {
            "mensaje_id": estado["mensaje"]["id"],
            "cuit": estado["cliente"]["cuit"],
            "forma_pago": estado["validacion"]["forma_pago"],
            "renglones": estado["validacion"]["renglones"],
            "comentario": estado["decision_humana"]["comentario"],
        }
    )
    total = pesos(registro["total"])
    detalle = (
        f"total {total}" if registro["nuevo"] else f"ya estaba registrado con un total de {total}"
    )
    return {"resultado": "confirmado", "log": [f"confirmar_pedido: {detalle}"]}


def rechazar_pedido(estado: EstadoPedido) -> dict:
    humana = estado.get("decision_humana")
    if humana:
        motivo = f"lo rechazó una persona: {humana['comentario'] or 'sin comentario'}"
    else:
        motivo = "; ".join(estado["validacion"]["alertas"])
    return {"resultado": "rechazado", "log": [f"rechazar_pedido: {motivo}"]}


def derivar_humano(estado: EstadoPedido) -> dict:
    if "validacion" in estado:
        motivo = "; ".join(estado["validacion"]["alertas"])
    else:
        motivo = estado.get("motivo_clasificacion", "")
    return {"resultado": "derivado", "log": [f"derivar_humano: {motivo}"]}
