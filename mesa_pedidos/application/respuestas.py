"""El caso de uso del RAG: responder una consulta citando documento y página."""

from dataclasses import replace

from mesa_pedidos.application.modelos import Fragmento, RespuestaConsulta
from mesa_pedidos.application.puertos import LLMPort, RetrieverPort


def responder_pregunta(
    pregunta: str,
    retriever: RetrieverPort,
    llm: LLMPort,
    datos_cliente: str = "No informados.",
    fecha: str = "No informada.",
) -> RespuestaConsulta:
    """Busca los fragmentos relevantes y le pide al LLM una respuesta con citas.

    `datos_cliente` le da al LLM la provincia y la categoría del cliente: con eso puede
    saber, por ejemplo, en qué zona de flete cae, sin que el cliente lo diga.
    """
    fragmentos = retriever.buscar(pregunta)
    respuesta = llm.responder(pregunta, fragmentos, datos_cliente=datos_cliente, fecha=fecha)
    return filtrar_citas(respuesta, fragmentos)


def filtrar_citas(respuesta: RespuestaConsulta, fragmentos: list[Fragmento]) -> RespuestaConsulta:
    """Descarta las citas que no corresponden a ningún fragmento recuperado.

    El LLM podría citar una página que nunca vio. Solo dejamos las que podemos verificar.
    """
    recuperadas = {(f.documento, f.pagina) for f in fragmentos}
    citas = [c for c in respuesta.citas if (c.documento, c.pagina) in recuperadas]
    return replace(respuesta, citas=citas)
