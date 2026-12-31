import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from falsos import LLMFalso, RetrieverFalso

from mesa_pedidos.adapters.diferidos import LLMDiferido, RetrieverDiferido
from mesa_pedidos.application.modelos import RespuestaConsulta


def test_dos_primeros_usos_simultaneos_crean_el_retriever_una_sola_vez():
    creados = []

    def crear():
        time.sleep(0.05)
        creados.append(RetrieverFalso())
        return creados[-1]

    retriever = RetrieverDiferido(crear)
    salida = Barrier(2)

    def buscar(pregunta):
        salida.wait()
        return retriever.buscar(pregunta)

    with ThreadPoolExecutor(max_workers=2) as hilos:
        resultados = list(hilos.map(buscar, ["flete", "garantía"]))

    assert len(creados) == 1
    assert resultados == [creados[0].fragmentos] * 2


def test_si_no_se_pudo_crear_el_llm_el_proximo_uso_reintenta():
    respuesta = RespuestaConsulta(
        razonamiento="", respuesta="$175.000", citas=[], contexto_suficiente=True
    )
    intentos = iter([ConnectionError("sin red"), LLMFalso(respuesta)])

    def crear():
        intento = next(intentos)
        if isinstance(intento, Exception):
            raise intento
        return intento

    llm = LLMDiferido(crear)

    with pytest.raises(ConnectionError):
        llm.responder("flete", [], "", "")
    assert llm.responder("flete", [], "", "") == respuesta
