"""Decide qué hacer con un pedido, según las Condiciones Comerciales.

Las decisiones de plata tienen que ser deterministas y auditables. Cada regla que se
dispara deja una alerta, y gana la más grave: rechazar > derivar > humano > confirmar.
"""

from mesa_pedidos.domain import reglas
from mesa_pedidos.domain.modelos import (
    Alerta,
    Cliente,
    Cotizacion,
    Linea,
    Pedido,
    Renglon,
    Validacion,
)

GRAVEDAD = ("rechazar", "derivar", "humano")


def validar(cliente: Cliente | None, pedido: Pedido) -> Validacion:
    if cliente is None:
        return _resolver([Alerta("derivar", "El CUIT no corresponde a ningún cliente registrado.")])
    if pedido.desconocidos:
        return _resolver(
            [
                Alerta(
                    "derivar",
                    f"No existe el SKU {d.sku} en el catálogo. "
                    f"Parecidos: {', '.join(d.sugerencias) or 'ninguna'}.",
                )
                for d in pedido.desconocidos
            ]
        )
    if not pedido.lineas:
        return _resolver(
            [Alerta("derivar", "No se pudo identificar ningún producto en el mensaje.")]
        )

    cotizacion = cotizar(cliente, pedido)
    alertas = [
        *_stock(pedido),
        *_pedido_minimo(cliente, cotizacion),
        *_descuento_solicitado(pedido),
        *_cuenta_corriente(cliente, pedido, cotizacion),
        *_mora(cliente),
    ]
    return _resolver(alertas, cotizacion)


def cotizar(cliente: Cliente, pedido: Pedido) -> Cotizacion:
    """Escala por volumen (art. 4) más descuento habitual, con tope por renglón (art. 5)."""
    neto_lista = sum(linea.cantidad * linea.producto.precio_lista for linea in pedido.lineas)
    descuento_volumen = reglas.descuento_por_volumen(neto_lista)
    descuento = cliente.descuento_habitual + descuento_volumen
    renglones = [_renglon(linea, descuento) for linea in pedido.lineas]
    neto = round(sum(r.neto for r in renglones), 2)
    iva = round(sum(r.iva for r in renglones), 2)
    return Cotizacion(
        renglones=renglones,
        neto_lista=neto_lista,
        descuento_volumen=descuento_volumen,
        neto=neto,
        iva=iva,
        total=round(neto + iva, 2),
        forma_pago=reglas.forma_pago_efectiva(pedido.forma_pago, cliente),
        credito_disponible=cliente.credito_disponible,
    )


def pesos(monto: float) -> str:
    """$1.234.567, con punto de miles como se escribe en Argentina."""
    return f"${monto:,.0f}".replace(",", ".")


def _resolver(alertas: list[Alerta], cotizacion: Cotizacion | None = None) -> Validacion:
    ordenadas = sorted(alertas, key=lambda alerta: GRAVEDAD.index(alerta.decision))
    decision = ordenadas[0].decision if ordenadas else "confirmar"
    return Validacion(decision, ordenadas, cotizacion)


def _renglon(linea: Linea, descuento_cliente: float) -> Renglon:
    producto = linea.producto
    descuento = min(descuento_cliente, reglas.tope_descuento(producto))
    neto = round(linea.cantidad * producto.precio_lista * (1 - descuento / 100), 2)
    return Renglon(
        sku=producto.sku,
        nombre=producto.nombre,
        cantidad=linea.cantidad,
        precio_lista=producto.precio_lista,
        descuento=descuento,
        neto=neto,
        iva=round(neto * producto.alicuota_iva / 100, 2),
        deposito=producto.deposito,
    )


def _stock(pedido: Pedido) -> list[Alerta]:
    """Art. 9: nunca se confirma con stock que no existe; alguien ofrece alternativas."""
    return [
        Alerta(
            "humano",
            f"Stock insuficiente de {linea.producto.sku}: pide {linea.cantidad}, "
            f"hay {linea.producto.stock}.",
        )
        for linea in pedido.lineas
        if linea.cantidad > linea.producto.stock
    ]


def _pedido_minimo(cliente: Cliente, cotizacion: Cotizacion) -> list[Alerta]:
    """Art. 3: por debajo del mínimo no se rechaza, queda en espera."""
    minimo = reglas.PEDIDO_MINIMO[cliente.categoria]
    if cotizacion.neto >= minimo:
        return []
    return [
        Alerta(
            "derivar",
            f"Neto {pesos(cotizacion.neto)} por debajo del mínimo de {pesos(minimo)}: "
            "queda en espera.",
        )
    ]


def _descuento_solicitado(pedido: Pedido) -> list[Alerta]:
    """Art. 5: un descuento por encima del tope lo autoriza Gerencia."""
    tope = min(reglas.tope_descuento(linea.producto) for linea in pedido.lineas)
    solicitado = pedido.descuento_solicitado
    if solicitado is None or solicitado <= tope:
        return []
    return [
        Alerta(
            "humano",
            f"Pide {solicitado:g}% de descuento y el tope es {tope:g}%: lo autoriza Gerencia.",
        )
    ]


def _cuenta_corriente(cliente: Cliente, pedido: Pedido, cotizacion: Cotizacion) -> list[Alerta]:
    """Arts. 6 y 7: crédito, categoría y plazo. No aplica si paga anticipado."""
    if cotizacion.forma_pago != "cuenta_corriente":
        return []
    alertas = []
    if cliente.mora_dias > reglas.MORA_SUSPENDE or cliente.estado == "suspendido":
        alertas.append(
            Alerta(
                "rechazar",
                f"Cliente {cliente.estado} con {cliente.mora_dias} días de mora: no se le toman "
                "pedidos en cuenta corriente, solo con pago anticipado.",
            )
        )
    elif not cliente.alcanza_credito(cotizacion.neto):
        alertas.append(
            Alerta(
                "humano",
                f"El neto {pesos(cotizacion.neto)} supera el crédito disponible "
                f"{pesos(cliente.credito_disponible)}.",
            )
        )
    if cliente.categoria == "C":
        alertas.append(
            Alerta("humano", "Cuenta corriente para categoría C: requiere autorización.")
        )
    if pedido.plazo_dias and pedido.plazo_dias > cliente.dias_plazo:
        alertas.append(
            Alerta(
                "humano",
                f"Pide {pedido.plazo_dias} días de plazo y su condición es {cliente.dias_plazo}.",
            )
        )
    return alertas


def _mora(cliente: Cliente) -> list[Alerta]:
    """Art. 7: con mora intermedia, todo pedido requiere autorización."""
    if reglas.MORA_REQUIERE_AUTORIZACION <= cliente.mora_dias <= reglas.MORA_SUSPENDE:
        return [
            Alerta(
                "humano", f"{cliente.mora_dias} días de mora: todo pedido requiere autorización."
            )
        ]
    return []
