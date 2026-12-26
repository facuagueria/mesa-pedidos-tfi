"""Lo que la aplicación necesita del exterior, sin decir con qué tecnología se cumple."""

from typing import Protocol

from mesa_pedidos.domain.modelos import Cliente, Producto


class CatalogoPort(Protocol):
    def buscar(self, sku: str) -> Producto | None: ...

    def parecidos(self, sku: str) -> list[str]:
        """Los SKU del catálogo más parecidos, para sugerir cuando uno no existe."""
        ...


class ClientesPort(Protocol):
    def buscar(self, cuit: str) -> Cliente | None:
        """Recibe el CUIT solo con dígitos."""
        ...
