import ast
import sys
from pathlib import Path

import pytest

import mesa_pedidos

PAQUETE = Path(mesa_pedidos.__file__).parent


def modulos_importados(archivo: Path) -> set[str]:
    modulos = set()
    for nodo in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Import):
            modulos.update(alias.name for alias in nodo.names)
        elif isinstance(nodo, ast.ImportFrom):
            modulos.add("." * nodo.level + (nodo.module or ""))
    return modulos


def permitido(modulo: str, capas: set[str]) -> bool:
    if modulo.split(".")[0] in sys.stdlib_module_names:
        return True
    return any(
        modulo == f"mesa_pedidos.{capa}" or modulo.startswith(f"mesa_pedidos.{capa}.")
        for capa in capas
    )


@pytest.mark.parametrize(
    ("capa", "puede_importar"),
    [("domain", {"domain"}), ("application", {"domain", "application"})],
)
def test_las_dependencias_apuntan_hacia_adentro(capa, puede_importar):
    archivos = list((PAQUETE / capa).rglob("*.py"))
    assert archivos, f"No existe mesa_pedidos/{capa}/"
    prohibidos = {
        f"{archivo.name}: {modulo}"
        for archivo in archivos
        for modulo in modulos_importados(archivo)
        if not permitido(modulo, puede_importar)
    }
    assert prohibidos == set()
