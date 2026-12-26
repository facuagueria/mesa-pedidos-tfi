from dataclasses import FrozenInstanceError

import pytest

from mesa_pedidos.domain.modelos import Cliente


def crear_cliente(**cambios) -> Cliente:
    datos = {
        "cuit": "30-00000000-0",
        "razon_social": "Cliente de prueba",
        "provincia": "Córdoba",
        "localidad": "Córdoba",
        "condicion_iva": "Responsable Inscripto",
        "categoria": "A",
        "limite_credito": 1_000_000.0,
        "saldo_actual": 400_000.0,
        "dias_plazo": 30,
        "descuento_habitual": 10.0,
        "estado": "activo",
        "mora_dias": 0,
    }
    return Cliente(**(datos | cambios))


def test_credito_disponible_es_limite_menos_saldo():
    assert crear_cliente().credito_disponible == 600_000


def test_alcanza_credito_incluye_el_monto_exacto():
    cliente = crear_cliente()
    assert cliente.alcanza_credito(600_000)
    assert not cliente.alcanza_credito(600_001)


def test_un_cliente_no_se_puede_modificar():
    with pytest.raises(FrozenInstanceError):
        crear_cliente().saldo_actual = 0
