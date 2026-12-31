"""La configuración y el composition root: el único lugar que elige y conecta adaptadores.

Todo lo que dependa del entorno (claves, modelos) se lee de variables de entorno,
y todas las rutas se arman desde la raíz del repo para que los scripts funcionen
sin importar desde qué carpeta se ejecuten.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from langchain_community.vectorstores import FAISS
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph
from mcp.server import MCPServer

from mesa_pedidos.adapters import api, grafo, indexado, llm, retriever, servidor_mcp
from mesa_pedidos.adapters.datos_csv import CatalogoCsv, ClientesCsv
from mesa_pedidos.adapters.diferidos import FaltaClave, LLMDiferido, RetrieverDiferido
from mesa_pedidos.adapters.pedidos_sqlite import PedidosSqlite
from mesa_pedidos.application.puertos import LLMPort, RetrieverPort

RAIZ = Path(__file__).resolve().parent.parent

load_dotenv(RAIZ / ".env")

# Datos de entrada, tal como los entrega la cátedra
DIR_DATOS = RAIZ / "datos"
DIR_POLITICAS = DIR_DATOS / "politicas"
CATALOGO_CSV = DIR_DATOS / "catalogo.csv"
CLIENTES_CSV = DIR_DATOS / "clientes.csv"
BANDEJA_JSONL = DIR_DATOS / "bandeja.jsonl"
GOLDEN_SET_JSON = DIR_DATOS / "golden_set.json"

# Artefactos generados (no se versionan)
DIR_ARTEFACTOS = RAIZ / "artefactos"
DIR_INDICE = DIR_ARTEFACTOS / "indice_faiss"
CHECKPOINTS_DB = DIR_ARTEFACTOS / "checkpoints.sqlite"
PEDIDOS_DB = DIR_ARTEFACTOS / "pedidos.sqlite"

# Modelos
MODELO_LLM = os.getenv("MODELO_LLM", "gemini-3.5-flash-lite")
MODELO_EMBEDDINGS = os.getenv("MODELO_EMBEDDINGS", "gemini-embedding-001")

# Retriever: "hibrido" (BM25 + denso, Clase 5) o "denso" (solo FAISS). Se puede
# cambiar para comparar las dos configuraciones con evaluar.py.
RETRIEVER = os.getenv("RETRIEVER", "hibrido")


def hay_clave() -> bool:
    return bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"))


def _exigir_clave() -> None:
    if not hay_clave():
        raise FaltaClave("Falta la clave de Gemini: completá GOOGLE_API_KEY en el archivo .env.")


def crear_llm() -> LLMPort:
    _exigir_clave()
    return llm.crear_llm(MODELO_LLM)


def crear_retriever() -> RetrieverPort:
    _exigir_clave()
    indice = indexado.cargar_indice(
        indexado.crear_embeddings(MODELO_EMBEDDINGS), MODELO_EMBEDDINGS, DIR_POLITICAS, DIR_INDICE
    )
    chunks = indexado.partir_en_chunks(indexado.cargar_paginas(DIR_POLITICAS))
    return retriever.crear_retriever(RETRIEVER, indice, chunks)


def reconstruir_indice() -> FAISS:
    """Vuelve a indexar los PDF aunque ya exista un índice."""
    return indexado.construir_indice(
        indexado.crear_embeddings(MODELO_EMBEDDINGS), MODELO_EMBEDDINGS, DIR_POLITICAS, DIR_INDICE
    )


def abrir_checkpointer() -> BaseCheckpointSaver:
    return grafo.abrir_checkpointer(CHECKPOINTS_DB)


def crear_grafo(checkpointer: BaseCheckpointSaver) -> CompiledStateGraph:
    return grafo.construir_grafo(
        llm=LLMDiferido(crear_llm),
        retriever=RetrieverDiferido(crear_retriever),
        catalogo=CatalogoCsv(CATALOGO_CSV),
        clientes=ClientesCsv(CLIENTES_CSV),
        pedidos=PedidosSqlite(PEDIDOS_DB),
        checkpointer=checkpointer,
    )


def crear_api() -> FastAPI:
    return api.crear_app(
        crear_grafo(abrir_checkpointer()),
        PedidosSqlite(PEDIDOS_DB).buscar,
        clave_configurada=hay_clave(),
    )


def crear_servidor_mcp() -> MCPServer:
    """Conecta solo los datos de consulta: el servidor no recibe dónde se guardan los pedidos."""
    return servidor_mcp.crear_servidor(CatalogoCsv(CATALOGO_CSV), ClientesCsv(CLIENTES_CSV))
