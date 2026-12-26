from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Cliente:
    cuit: str
    razon_social: str
    provincia: str
    localidad: str
    condicion_iva: str
    categoria: Literal["A", "B", "C"]
    limite_credito: float
    saldo_actual: float
    dias_plazo: int
    descuento_habitual: float
    estado: Literal["activo", "suspendido"]
    mora_dias: int

    @property
    def credito_disponible(self) -> float:
        """Límite menos saldo actual (Condiciones Comerciales, art. 7)."""
        return self.limite_credito - self.saldo_actual

    def alcanza_credito(self, monto_neto: float) -> bool:
        return monto_neto <= self.credito_disponible
