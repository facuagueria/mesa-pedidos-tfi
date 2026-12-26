"""Los casos de uso de lectura con datos en memoria: sin CSV y sin LangChain."""

from test_modelos import crear_cliente
from test_validacion import crear_producto

from mesa_pedidos.application.consultas import consultar_credito, consultar_producto


class CatalogoEnMemoria:
    def __init__(self, *productos):
        self.productos = {p.sku: p for p in productos}

    def buscar(self, sku):
        return self.productos.get(sku)

    def parecidos(self, sku):
        return [s for s in self.productos if s[:-1] == sku[:-1]]


class ClientesEnMemoria:
    def __init__(self, **por_cuit):
        self.clientes = por_cuit

    def buscar(self, cuit):
        return self.clientes.get(f"c{cuit}")


CATALOGO = CatalogoEnMemoria(crear_producto(sku="HE-4330", precio_lista=100.0))
CLIENTES = ClientesEnMemoria(c30000000000=crear_cliente())


def test_el_producto_se_encuentra_con_minusculas_y_espacios():
    producto = consultar_producto(" he-4330 ", CATALOGO)

    assert producto["encontrado"] is True
    assert producto["sku"] == "HE-4330"
    assert producto["precio_lista"] == 100.0


def test_un_sku_inexistente_trae_sugerencias():
    assert consultar_producto("he-4331", CATALOGO) == {
        "encontrado": False,
        "sku": "HE-4331",
        "error": "No existe el SKU HE-4331 en el catálogo.",
        "sugerencias": ["HE-4330"],
    }


def test_el_credito_se_calcula_con_o_sin_guiones_en_el_cuit():
    for cuit in ("30-00000000-0", "30000000000"):
        credito = consultar_credito(cuit, CLIENTES, monto_neto=600_000)
        assert credito["credito_disponible"] == 600_000
        assert credito["alcanza_credito"] is True

    assert consultar_credito("30000000000", CLIENTES, 600_001)["alcanza_credito"] is False


def test_un_cuit_desconocido_devuelve_error_y_no_una_excepcion():
    assert consultar_credito("20-00000000-0", CLIENTES) == {
        "encontrado": False,
        "cuit": "20-00000000-0",
        "error": "No hay ningún cliente con CUIT 20-00000000-0.",
    }
