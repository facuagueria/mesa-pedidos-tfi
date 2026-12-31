"""Prueba que el sistema se levanta sin clave y que un pedido en espera sobrevive al contenedor.

python3 tests/probar_docker.py

Usa un proyecto de compose propio, con su volumen y un puerto libre, y lo borra al terminar.
"""

import json
import os
import socket
import subprocess
import sys
from http.client import HTTPConnection
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PROYECTO = "mesa-pedidos-prueba-docker"
REAL = ("-f", "docker-compose.yml")
FALSA = (*REAL, "-f", "tests/docker-compose.falsa.yml")

MENSAJE = {"id": "MSG-1", "cuit": "30-71455982-2", "texto": "Mandame 100 discos AB-1020"}


class Fallo(Exception):
    """Una comprobación que no se cumplió."""


def puerto_libre() -> int:
    with socket.socket() as enchufe:
        enchufe.bind(("127.0.0.1", 0))
        return enchufe.getsockname()[1]


PUERTO = puerto_libre()


def compose(*orden: str, archivos: tuple[str, ...] = REAL) -> str:
    hecho = subprocess.run(
        ["docker", "compose", "-p", PROYECTO, *archivos, *orden],
        cwd=RAIZ,
        env=os.environ | {"PUERTO": str(PUERTO)},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
    )
    if hecho.returncode != 0:
        raise Fallo(f"docker compose {' '.join(orden)}\n{hecho.stdout}")
    return hecho.stdout


def levantar(*opciones: str, archivos: tuple[str, ...] = REAL) -> None:
    compose("up", "--wait", "--wait-timeout", "120", *opciones, archivos=archivos)


def borrar_todo() -> None:
    compose("down", "-v", "--rmi", "local")


def pedir(metodo: str, ruta: str, cuerpo: dict | None = None) -> tuple[int, dict]:
    datos = None if cuerpo is None else json.dumps(cuerpo)
    conexion = HTTPConnection("127.0.0.1", PUERTO, timeout=30)
    try:
        conexion.request(metodo, ruta, datos, {"Content-Type": "application/json"})
        respuesta = conexion.getresponse()
        return respuesta.status, json.loads(respuesta.read())
    finally:
        conexion.close()


def comprobar(que: str, obtenido: object, esperado: object) -> None:
    if obtenido != esperado:
        raise Fallo(f"{que}\n  esperado: {esperado}\n  obtenido: {obtenido}")
    print(f"ok     {que}", flush=True)


def probar() -> None:
    print("Construyendo la imagen. La primera vez puede tardar unos minutos.", flush=True)
    levantar("--build", archivos=FALSA)
    codigo, en_espera = pedir("POST", "/mensajes", MENSAJE)
    comprobar(
        "un pedido enviado queda esperando aprobación",
        (codigo, en_espera.get("estado")),
        (200, "esperando_aprobacion"),
    )
    comprobar("sin aprobar no hay pedido guardado", pedir("GET", "/pedidos/MSG-1")[0], 404)

    compose("down")
    levantar()
    comprobar(
        "un contenedor nuevo arranca sin clave",
        pedir("GET", "/health"),
        (200, {"estado": "ok", "clave_configurada": False}),
    )
    comprobar(
        "el pedido sigue esperando, idéntico", pedir("GET", "/mensajes/MSG-1"), (200, en_espera)
    )
    codigo, decidido = pedir("POST", "/mensajes/MSG-1/decision", {"aprobado": True})
    comprobar("se aprueba sin clave", (codigo, decidido.get("estado")), (200, "confirmado"))
    codigo, guardado = pedir("GET", "/pedidos/MSG-1")
    comprobar("queda guardado con su total", (codigo, guardado.get("total")), (200, 346_060))

    compose("down")
    levantar()
    comprobar(
        "el pedido guardado sobrevive a otro contenedor",
        pedir("GET", "/pedidos/MSG-1"),
        (200, guardado),
    )

    codigo, error = pedir("POST", "/mensajes", MENSAJE | {"id": "MSG-2"})
    comprobar(
        "un mensaje nuevo avisa que falta GOOGLE_API_KEY",
        (codigo, "GOOGLE_API_KEY" in str(error)),
        (503, True),
    )


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if (RAIZ / ".env").exists():
        print("Hay un archivo .env y esta prueba es sin clave: correla en un clon limpio.")
        return 1
    borrar_todo()
    try:
        probar()
    except (Fallo, OSError, ValueError) as error:
        print(f"FALLÓ  {error}\n\nLogs del contenedor:\n{compose('logs', '--no-color')}")
        return 1
    finally:
        borrar_todo()
    print("Todo en orden.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
