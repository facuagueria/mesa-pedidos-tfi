"""Cumple los puertos de datos leyendo los CSV de la empresa."""

import csv
from difflib import get_close_matches
from pathlib import Path

from mesa_pedidos.domain.modelos import Cliente, Producto, normalizar_cuit


class CatalogoCsv:
    def __init__(self, ruta: Path) -> None:
        self._productos = {fila["sku"]: _producto(fila) for fila in _leer(ruta)}

    def buscar(self, sku: str) -> Producto | None:
        return self._productos.get(sku)

    def parecidos(self, sku: str) -> list[str]:
        return get_close_matches(sku, list(self._productos), n=3, cutoff=0.6)


class ClientesCsv:
    def __init__(self, ruta: Path) -> None:
        self._clientes = {normalizar_cuit(fila["cuit"]): _cliente(fila) for fila in _leer(ruta)}

    def buscar(self, cuit: str) -> Cliente | None:
        return self._clientes.get(cuit)


def _leer(ruta: Path) -> list[dict[str, str]]:
    # utf-8-sig descarta el BOM que agrega Excel; sin esto la primera columna
    # tendría un carácter invisible delante del nombre.
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        return list(csv.DictReader(archivo))


def _producto(fila: dict[str, str]) -> Producto:
    return Producto(
        sku=fila["sku"],
        nombre=fila["nombre"],
        rubro=fila["rubro"],
        marca=fila["marca"],
        unidad=fila["unidad"],
        precio_lista=float(fila["precio_lista"]),
        alicuota_iva=float(fila["alicuota_iva"]),
        stock=int(fila["stock"]),
        deposito=fila["deposito"],
    )


def _cliente(fila: dict[str, str]) -> Cliente:
    return Cliente(
        cuit=fila["cuit"],
        razon_social=fila["razon_social"],
        provincia=fila["provincia"],
        localidad=fila["localidad"],
        condicion_iva=fila["condicion_iva"],
        categoria=fila["categoria"],
        limite_credito=float(fila["limite_credito"]),
        saldo_actual=float(fila["saldo_actual"]),
        dias_plazo=int(fila["dias_plazo"]),
        descuento_habitual=float(fila["descuento_habitual"]),
        estado=fila["estado"],
        mora_dias=int(fila["mora_dias"]),
    )
