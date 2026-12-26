"""El adaptador contra los CSV reales de la empresa."""

from mesa_pedidos import config
from mesa_pedidos.adapters.datos_csv import CatalogoCsv, ClientesCsv

CATALOGO = CatalogoCsv(config.CATALOGO_CSV)
CLIENTES = ClientesCsv(config.CLIENTES_CSV)


def test_lee_un_producto_con_los_numeros_convertidos():
    producto = CATALOGO.buscar("AB-1020")

    assert producto.precio_lista == 3250.0
    assert producto.stock == 1840
    assert producto.deposito == "Cordoba"


def test_sugiere_los_sku_parecidos():
    assert CATALOGO.buscar("HE-4331") is None
    assert "HE-4330" in CATALOGO.parecidos("HE-4331")


def test_lee_un_cliente_por_cuit_sin_guiones():
    # El Tornillo Feliz: límite 4.500.000, saldo 1.280.000
    cliente = CLIENTES.buscar("30714559822")

    assert cliente.razon_social == "Ferreteria El Tornillo Feliz S.R.L."
    assert cliente.credito_disponible == 3_220_000


def test_un_cuit_que_no_esta_devuelve_none():
    assert CLIENTES.buscar("20000000000") is None


def test_un_excel_con_bom_se_lee_igual(tmp_path):
    encabezado, fila = config.CATALOGO_CSV.read_text("utf-8-sig").splitlines()[:2]
    con_bom, sin_bom = tmp_path / "con.csv", tmp_path / "sin.csv"
    con_bom.write_text(f"{encabezado}\n{fila}\n", "utf-8-sig")
    sin_bom.write_text(f"{encabezado}\n{fila}\n", "utf-8")

    sku = fila.split(",")[0]
    assert CatalogoCsv(con_bom).buscar(sku).sku == sku
    assert CatalogoCsv(sin_bom).buscar(sku).sku == sku
