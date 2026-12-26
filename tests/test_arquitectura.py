import ast
import sys
from pathlib import Path

import mesa_pedidos

DOMINIO = Path(mesa_pedidos.__file__).parent / "domain"


def modulos_importados(archivo: Path) -> set[str]:
    modulos = set()
    for nodo in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Import):
            modulos.update(alias.name for alias in nodo.names)
        elif isinstance(nodo, ast.ImportFrom):
            modulos.add("." * nodo.level + (nodo.module or ""))
    return modulos


def permitido(modulo: str) -> bool:
    return (
        modulo.split(".")[0] in sys.stdlib_module_names
        or modulo == "mesa_pedidos.domain"
        or modulo.startswith("mesa_pedidos.domain.")
    )


def test_el_dominio_solo_importa_python_y_dominio():
    archivos = list(DOMINIO.rglob("*.py"))
    assert archivos, "No existe mesa_pedidos/domain/"
    prohibidos = {
        f"{archivo.name}: {modulo}"
        for archivo in archivos
        for modulo in modulos_importados(archivo)
        if not permitido(modulo)
    }
    assert prohibidos == set()
