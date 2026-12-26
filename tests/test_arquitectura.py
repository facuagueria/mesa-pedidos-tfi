import ast
import sys
from pathlib import Path

import pytest

import mesa_pedidos

PAQUETE = Path(mesa_pedidos.__file__).parent


def importados(archivo: Path) -> set[str]:
    """Los nombres completos: `from mesa_pedidos import config` da `mesa_pedidos.config`."""
    nombres = set()
    for nodo in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Import):
            nombres.update(alias.name for alias in nodo.names)
        elif isinstance(nodo, ast.ImportFrom):
            modulo = "." * nodo.level + (nodo.module or "")
            nombres.update(f"{modulo}.{alias.name}" for alias in nodo.names)
    return nombres


def pertenece(nombre: str, modulo: str) -> bool:
    return nombre == modulo or nombre.startswith(f"{modulo}.")


def permitido(nombre: str, capas: set[str]) -> bool:
    return nombre.split(".")[0] in sys.stdlib_module_names or any(
        pertenece(nombre, f"mesa_pedidos.{capa}") for capa in capas
    )


@pytest.mark.parametrize(
    ("capa", "puede_importar"),
    [("domain", {"domain"}), ("application", {"domain", "application"})],
)
def test_las_dependencias_apuntan_hacia_adentro(capa, puede_importar):
    archivos = list((PAQUETE / capa).rglob("*.py"))
    assert archivos, f"No existe mesa_pedidos/{capa}/"
    prohibidos = {
        f"{archivo.name}: {nombre}"
        for archivo in archivos
        for nombre in importados(archivo)
        if not permitido(nombre, puede_importar)
    }
    assert prohibidos == set()


def test_ningun_adaptador_importa_config():
    archivos = list((PAQUETE / "adapters").rglob("*.py"))
    assert archivos, "No existe mesa_pedidos/adapters/"
    importan_config = {
        archivo.name
        for archivo in archivos
        for nombre in importados(archivo)
        if pertenece(nombre, "mesa_pedidos.config")
    }
    assert importan_config == set()
