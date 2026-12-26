"""Responde una pregunta suelta con el RAG, sin pasar por el grafo.

uv run python preguntar.py "cuánto sale el flete a Neuquén"
"""

import sys

from mesa_pedidos.adapters.llm import crear_llm
from mesa_pedidos.adapters.retriever import crear_retriever
from mesa_pedidos.application.respuestas import responder_pregunta

if __name__ == "__main__":
    pregunta = " ".join(sys.argv[1:]) or "cuánto sale el flete a Neuquén"
    resultado = responder_pregunta(pregunta, crear_retriever(), crear_llm())
    print(resultado.respuesta)
    for cita in resultado.citas:
        print(f"  - {cita.documento}, pág. {cita.pagina}")
    if not resultado.contexto_suficiente:
        print("  (el contexto no alcanzó para responder)")
