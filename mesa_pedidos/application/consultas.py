"""Los casos de uso de lectura: consultar un producto y la cuenta corriente de un cliente."""

from dataclasses import asdict

from mesa_pedidos.application.puertos import CatalogoPort, ClientesPort
from mesa_pedidos.domain.modelos import normalizar_cuit


def consultar_producto(sku: str, catalogo: CatalogoPort) -> dict:
    """Devuelve los datos del producto, o un error con SKUs parecidos para sugerir."""
    sku = sku.strip().upper()
    producto = catalogo.buscar(sku)
    if producto is None:
        return {
            "encontrado": False,
            "sku": sku,
            "error": f"No existe el SKU {sku} en el catálogo.",
            "sugerencias": catalogo.parecidos(sku),
        }
    return {"encontrado": True, **asdict(producto)}


def consultar_credito(cuit: str, clientes: ClientesPort, monto_neto: float = 0.0) -> dict:
    """Devuelve la situación crediticia del cliente y si `monto_neto` entra en su crédito.

    Solo informa los datos. Qué hacer con la mora o el estado lo decide el dominio.
    """
    cliente = clientes.buscar(normalizar_cuit(cuit))
    if cliente is None:
        return {
            "encontrado": False,
            "cuit": cuit,
            "error": f"No hay ningún cliente con CUIT {cuit}.",
        }
    return {
        "encontrado": True,
        **asdict(cliente),
        "credito_disponible": cliente.credito_disponible,
        "monto_neto": monto_neto,
        "alcanza_credito": cliente.alcanza_credito(monto_neto),
    }
