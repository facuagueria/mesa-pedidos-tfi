"""La comparación contra el golden set, con casos armados a mano."""

import pytest

from evaluar import comparar, main, resumir
from mesa_pedidos import config
from mesa_pedidos.adapters.diferidos import FaltaClave


def obtenido(**cambios):
    base = {"intencion": "consulta", "ruta": "responder_consulta", "respuesta": "", "citas": []}
    base.update({"items": [], "freno": False, **cambios})
    return base


def test_el_dato_clave_se_busca_sin_importar_tildes_ni_mayusculas():
    esperado = {
        "intencion": "consulta",
        "ruta": "responder_consulta",
        "debe_contener": ["Garantía"],
    }
    comparacion = comparar(obtenido(respuesta="La garantia es de 12 meses"), esperado)

    assert comparacion["ruta_ok"]
    assert comparacion["dato_clave_ok"]


def test_precision_y_recall_de_los_items():
    esperado = {
        "intencion": "pedido",
        "ruta": "confirmar_pedido",
        "items": [{"sku": "AB-1020", "cantidad": 200}, {"sku": "AB-1120", "cantidad": 50}],
    }
    extraidos = [{"sku": "AB-1020", "cantidad": 200}]
    comparacion = comparar(obtenido(intencion="pedido", items=extraidos), esperado)

    assert comparacion["items_precision"] == 1.0
    assert comparacion["items_recall"] == 0.5
    assert not comparacion["ruta_ok"]


@pytest.mark.parametrize(
    ("ruta", "freno", "correcto"),
    [
        ("confirmar_pedido", True, True),
        ("confirmar_pedido", False, False),
        ("aprobacion_humana", True, True),
        ("rechazar_pedido", False, True),
        ("rechazar_pedido", True, False),
    ],
)
def test_los_pedidos_que_se_pueden_aceptar_tienen_que_frenar(ruta, freno, correcto):
    esperado = {"intencion": "pedido", "ruta": ruta}
    comparacion = comparar(obtenido(intencion="pedido", ruta=ruta, freno=freno), esperado)

    assert comparacion["ruta_ok"]
    assert comparacion["freno_ok"] is correcto


def test_los_casos_con_error_no_cuentan_en_las_metricas():
    casos = [
        {
            "id": "A",
            "esperado": {"intencion": "derivar"},
            "comparacion": {"ruta_ok": True, "intencion_ok": True},
        },
        {"id": "B", "esperado": {"intencion": "consulta"}, "error": "429"},
    ]
    metricas = resumir(casos)

    assert metricas["casos_evaluados"] == 1
    assert metricas["casos_con_error"] == 1
    assert metricas["ruta_correcta"] == 1


def test_sin_clave_se_corta_y_no_pisa_la_evaluacion_anterior(tmp_path, monkeypatch, sin_clave):
    salida = tmp_path / "evaluacion.json"
    salida.write_text("anterior", "utf-8")
    monkeypatch.setattr(config, "PEDIDOS_DB", tmp_path / "pedidos.sqlite")
    monkeypatch.setattr("sys.argv", ["evaluar.py", "--de-nuevo", "--salida", str(salida)])

    with pytest.raises(FaltaClave):
        main()

    assert salida.read_text("utf-8") == "anterior"
