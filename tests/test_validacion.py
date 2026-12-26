"""Las reglas del negocio solas: sin CSV, sin grafo y sin LLM."""

import pytest
from test_modelos import crear_cliente

from mesa_pedidos.domain import reglas
from mesa_pedidos.domain.modelos import Linea, Pedido, Producto, SkuDesconocido
from mesa_pedidos.domain.validacion import validar


def crear_producto(**cambios) -> Producto:
    datos = {
        "sku": "XX-1000",
        "nombre": "Producto de prueba",
        "rubro": "Abrasivos",
        "marca": "Genérica",
        "unidad": "unidad",
        "precio_lista": 1_000.0,
        "alicuota_iva": 21.0,
        "stock": 10_000,
        "deposito": "Cordoba",
    }
    return Producto(**(datos | cambios))


def crear_pedido(cantidad=500, producto=None, **cambios) -> Pedido:
    datos = {
        "lineas": [Linea(producto or crear_producto(), cantidad)],
        "desconocidos": [],
        "forma_pago": "anticipado",
    }
    return Pedido(**(datos | cambios))


def textos(validacion) -> str:
    return " ".join(alerta.texto for alerta in validacion.alertas)


def test_escala_de_descuento_por_volumen():
    assert reglas.descuento_por_volumen(999_999) == 0
    assert reglas.descuento_por_volumen(1_000_000) == 5
    assert reglas.descuento_por_volumen(6_500_000) == 12


def test_un_pedido_sin_alertas_se_confirma_con_sus_totales():
    validacion = validar(crear_cliente(), crear_pedido(cantidad=500))

    assert validacion.decision == "confirmar"
    assert validacion.alertas == []
    assert validacion.cotizacion.neto_lista == 500_000
    assert validacion.cotizacion.neto == 450_000
    assert validacion.cotizacion.iva == 94_500
    assert validacion.cotizacion.total == 544_500


def test_sin_cliente_se_deriva_sin_cotizar():
    validacion = validar(None, crear_pedido())

    assert validacion.decision == "derivar"
    assert validacion.cotizacion is None


def test_sin_productos_se_deriva():
    assert validar(crear_cliente(), crear_pedido(lineas=[])).decision == "derivar"


def test_un_sku_desconocido_se_deriva_con_sugerencias():
    pedido = crear_pedido(desconocidos=[SkuDesconocido("XX-1001", ["XX-1000"])])
    validacion = validar(crear_cliente(), pedido)

    assert validacion.decision == "derivar"
    assert "Parecidos: XX-1000." in textos(validacion)


def test_pedir_justo_el_stock_no_alerta_y_uno_mas_si():
    producto = crear_producto(stock=500)

    assert validar(crear_cliente(), crear_pedido(500, producto)).decision == "confirmar"
    validacion = validar(crear_cliente(), crear_pedido(501, producto))
    assert validacion.decision == "humano"
    assert "pide 501, hay 500" in textos(validacion)


@pytest.mark.parametrize(
    ("categoria", "cantidad", "decision"),
    [
        ("A", 250, "confirmar"),
        ("A", 249, "derivar"),
        ("C", 120, "confirmar"),
        ("C", 119, "derivar"),
    ],
)
def test_el_pedido_minimo_depende_de_la_categoria(categoria, cantidad, decision):
    cliente = crear_cliente(categoria=categoria, descuento_habitual=0.0)
    assert validar(cliente, crear_pedido(cantidad)).decision == decision


@pytest.mark.parametrize(
    ("marca", "solicitado", "decision"),
    [
        ("Genérica", 20, "confirmar"),
        ("Genérica", 21, "humano"),
        ("Makita", 15, "confirmar"),
        ("Makita", 16, "humano"),
    ],
)
def test_un_descuento_por_encima_del_tope_lo_autoriza_una_persona(marca, solicitado, decision):
    producto = crear_producto(rubro="Herramienta electrica", marca=marca)
    pedido = crear_pedido(producto=producto, descuento_solicitado=solicitado)
    assert validar(crear_cliente(), pedido).decision == decision


def test_el_credito_solo_importa_en_cuenta_corriente():
    cliente = crear_cliente(limite_credito=449_999.0, saldo_actual=0.0)

    assert validar(cliente, crear_pedido(forma_pago="anticipado")).decision == "confirmar"
    validacion = validar(cliente, crear_pedido(forma_pago="cuenta_corriente"))
    assert validacion.decision == "humano"
    assert "supera el crédito disponible" in textos(validacion)


@pytest.mark.parametrize(
    ("dias_plazo", "forma_pago"), [(30, "cuenta_corriente"), (0, "anticipado")]
)
def test_si_no_indica_como_paga_se_usa_su_condicion_habitual(dias_plazo, forma_pago):
    cliente = crear_cliente(dias_plazo=dias_plazo)
    validacion = validar(cliente, crear_pedido(forma_pago="no_indica"))
    assert validacion.cotizacion.forma_pago == forma_pago


def test_la_categoria_c_en_cuenta_corriente_requiere_autorizacion():
    pedido = crear_pedido(forma_pago="cuenta_corriente")
    assert validar(crear_cliente(categoria="C"), pedido).decision == "humano"


@pytest.mark.parametrize(("plazo", "decision"), [(30, "confirmar"), (31, "humano")])
def test_un_plazo_mayor_al_habitual_requiere_autorizacion(plazo, decision):
    pedido = crear_pedido(forma_pago="cuenta_corriente", plazo_dias=plazo)
    assert validar(crear_cliente(dias_plazo=30), pedido).decision == decision


@pytest.mark.parametrize(
    ("mora", "forma_pago", "decision"),
    [
        (29, "cuenta_corriente", "confirmar"),
        (30, "cuenta_corriente", "humano"),
        (60, "anticipado", "humano"),
        (61, "cuenta_corriente", "rechazar"),
        (61, "anticipado", "confirmar"),
    ],
)
def test_la_mora_cambia_lo_que_se_puede_hacer(mora, forma_pago, decision):
    pedido = crear_pedido(forma_pago=forma_pago)
    assert validar(crear_cliente(mora_dias=mora), pedido).decision == decision


def test_gana_la_alerta_mas_grave_y_va_primera():
    cliente = crear_cliente(estado="suspendido")
    pedido = crear_pedido(2, crear_producto(stock=1), forma_pago="cuenta_corriente")
    validacion = validar(cliente, pedido)

    assert validacion.decision == "rechazar"
    assert [a.decision for a in validacion.alertas] == ["rechazar", "derivar", "humano"]
