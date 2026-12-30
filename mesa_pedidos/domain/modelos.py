from dataclasses import dataclass
from typing import Literal

FormaPago = Literal["cuenta_corriente", "anticipado", "no_indica"]
Decision = Literal["rechazar", "derivar", "humano", "confirmar"]

PATRON_CUIT = r"^\d{2}-?\d{8}-?\d$"


def normalizar_cuit(cuit: str) -> str:
    """'30-71455982-2' y '30714559822' son el mismo CUIT: nos quedamos con los dígitos."""
    return "".join(c for c in cuit if c.isdigit())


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


@dataclass(frozen=True)
class Producto:
    sku: str
    nombre: str
    rubro: str
    marca: str
    unidad: str
    precio_lista: float
    alicuota_iva: float
    stock: int
    deposito: str


@dataclass(frozen=True)
class SkuDesconocido:
    """Un código que no está en el catálogo, con los parecidos para sugerir."""

    sku: str
    sugerencias: list[str]


@dataclass(frozen=True)
class Linea:
    producto: Producto
    cantidad: int


@dataclass(frozen=True)
class Pedido:
    """Lo que pidió el cliente, ya buscado en el catálogo."""

    lineas: list[Linea]
    desconocidos: list[SkuDesconocido]
    forma_pago: FormaPago
    plazo_dias: int | None = None
    descuento_solicitado: float | None = None


@dataclass(frozen=True)
class Renglon:
    sku: str
    nombre: str
    cantidad: int
    precio_lista: float
    descuento: float
    neto: float
    iva: float
    deposito: str


@dataclass(frozen=True)
class Cotizacion:
    renglones: list[Renglon]
    neto_lista: float
    descuento_volumen: float
    neto: float
    iva: float
    total: float
    forma_pago: FormaPago
    credito_disponible: float


@dataclass(frozen=True)
class PedidoConfirmado:
    """Lo que aprobó una persona. Los totales se calculan, así no contradicen a los renglones."""

    mensaje_id: str
    cuit: str
    forma_pago: FormaPago
    renglones: list[Renglon]
    comentario: str = ""

    @property
    def neto(self) -> float:
        return round(sum(renglon.neto for renglon in self.renglones), 2)

    @property
    def iva(self) -> float:
        return round(sum(renglon.iva for renglon in self.renglones), 2)

    @property
    def total(self) -> float:
        return round(self.neto + self.iva, 2)


@dataclass(frozen=True)
class Alerta:
    """Una regla que se disparó y la decisión que pide."""

    decision: Decision
    texto: str


@dataclass(frozen=True)
class Validacion:
    """La decisión sobre un pedido. Sin cotización si faltan datos para calcularla."""

    decision: Decision
    alertas: list[Alerta]
    cotizacion: Cotizacion | None = None
