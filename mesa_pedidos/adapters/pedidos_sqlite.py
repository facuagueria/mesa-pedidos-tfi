"""Los pedidos confirmados, en una tabla de SQLite."""

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from mesa_pedidos.domain.modelos import PedidoConfirmado, Renglon

CREAR_TABLA = """
CREATE TABLE IF NOT EXISTS pedidos (
    mensaje_id    TEXT NOT NULL PRIMARY KEY,
    cuit          TEXT NOT NULL,
    forma_pago    TEXT NOT NULL,
    renglones     TEXT NOT NULL,
    comentario    TEXT NOT NULL,
    registrado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""

GUARDAR = """
INSERT INTO pedidos (mensaje_id, cuit, forma_pago, renglones, comentario)
VALUES (?, ?, ?, ?, ?)
ON CONFLICT (mensaje_id) DO NOTHING
"""

BUSCAR = """
SELECT mensaje_id, cuit, forma_pago, renglones, comentario
FROM pedidos
WHERE mensaje_id = ?
"""


class PedidosSqlite:
    """Abre una conexión por operación, así se puede usar desde varios hilos."""

    def __init__(self, ruta: Path):
        self._ruta = ruta
        ruta.parent.mkdir(exist_ok=True)
        with closing(self._conectar()) as conexion, conexion:
            conexion.execute(CREAR_TABLA)

    def guardar(self, pedido: PedidoConfirmado) -> bool:
        renglones = json.dumps([asdict(r) for r in pedido.renglones], ensure_ascii=False)
        fila = (pedido.mensaje_id, pedido.cuit, pedido.forma_pago, renglones, pedido.comentario)
        with closing(self._conectar()) as conexion, conexion:
            return conexion.execute(GUARDAR, fila).rowcount == 1

    def buscar(self, mensaje_id: str) -> PedidoConfirmado | None:
        with closing(self._conectar()) as conexion:
            fila = conexion.execute(BUSCAR, (mensaje_id,)).fetchone()
        if fila is None:
            return None
        mensaje_id, cuit, forma_pago, renglones, comentario = fila
        return PedidoConfirmado(
            mensaje_id=mensaje_id,
            cuit=cuit,
            forma_pago=forma_pago,
            renglones=[Renglon(**renglon) for renglon in json.loads(renglones)],
            comentario=comentario,
        )

    def _conectar(self) -> sqlite3.Connection:
        return sqlite3.connect(self._ruta)
