import json
from decimal import Decimal

from .models import PersonSummary, SettlementResult, Transfer


def formatear_mxn(monto: Decimal, con_signo: bool = False) -> str:
    cuantizado = monto.quantize(Decimal("0.01"))
    absoluto = abs(cuantizado)
    base = f"${absoluto:,.2f} MXN"
    if cuantizado < Decimal("0.00"):
        return f"-{base}"
    if con_signo and cuantizado > Decimal("0.00"):
        return f"+{base}"
    return base


def _etiqueta_estado(resumen: PersonSummary) -> str:
    if resumen.estado == "recibe":
        return f"Recibe {formatear_mxn(resumen.saldo_neto)}"
    if resumen.estado == "debe_pagar":
        return f"Debe pagar {formatear_mxn(abs(resumen.saldo_neto))}"
    return "Al corriente ($0.00 MXN)"


def _detalle_cobro_transferencia(transferencia: Transfer) -> str:
    if transferencia.metodo_pago == "efectivo":
        return "Método: Efectivo"
    if transferencia.metodo_pago == "transferencia":
        return (
            f"Método: Transferencia bancaria | Banco: {transferencia.banco} | "
            f"Cuenta (CLABE): {transferencia.cuenta}"
        )
    return (
        f"Método: Efectivo o transferencia bancaria | Banco: {transferencia.banco} | "
        f"Cuenta (CLABE): {transferencia.cuenta}"
    )


def formatear_reporte_texto(resultado: SettlementResult) -> str:
    lineas: list[str] = []
    lineas.append("========================================================================")
    lineas.append(f"              CALCULADORA DE DIVISIÓN DE GASTOS ({resultado.moneda})")
    lineas.append("========================================================================")
    lineas.append("")
    lineas.append("1. DESGLOSE POR GASTO")
    lineas.append("------------------------------------------------------------------------")

    for item in resultado.desglose_gastos:
        lineas.append(
            f"  [#{item.indice}] {item.concepto} | Pagó: {item.pagado_por} | Total: {formatear_mxn(item.monto)}"
        )
        detalle_cuotas = ", ".join(
            f"{persona}: {formatear_mxn(cuota)}" for persona, cuota in item.cuotas.items()
        )
        lineas.append(f"       División ({len(item.participantes_activos)}): {detalle_cuotas}")
        if item.excluidos:
            lineas.append(f"       Excluidos: {', '.join(item.excluidos)}")
        if item.centavos_residuales > Decimal("0.00") and item.absorbido_por is not None:
            lineas.append(
                f"       Ajuste centavos: {item.absorbido_por} absorbe +{formatear_mxn(item.centavos_residuales)}"
            )

    lineas.append("")
    lineas.append("2. RESUMEN POR PERSONA")
    lineas.append("------------------------------------------------------------------------")

    filas: list[tuple[str, str, str, str, str]] = []
    total_pagado = Decimal("0.00")
    total_corresponde = Decimal("0.00")
    suma_saldos = Decimal("0.00")

    for persona in resultado.resumen_personas:
        total_pagado += persona.pagado
        total_corresponde += persona.le_corresponde
        suma_saldos += persona.saldo_neto
        filas.append(
            (
                persona.nombre,
                formatear_mxn(persona.pagado),
                formatear_mxn(persona.le_corresponde),
                formatear_mxn(persona.saldo_neto, con_signo=True),
                _etiqueta_estado(persona),
            )
        )

    encabezados = ("Persona", "Pagó", "Le corresponde", "Saldo neto", "Estado")
    fila_total = (
        "TOTAL",
        formatear_mxn(total_pagado),
        formatear_mxn(total_corresponde),
        formatear_mxn(suma_saldos),
        "CUADRA: SÍ" if resultado.cuadra else "CUADRA: NO",
    )

    todas = [encabezados, *filas, fila_total]
    anchos = [max(len(f[col]) for f in todas) for col in range(5)]

    def render_fila(cols: tuple[str, str, str, str, str]) -> str:
        return (
            f"  {cols[0]:<{anchos[0]}}  "
            f"{cols[1]:>{anchos[1]}}  "
            f"{cols[2]:>{anchos[2]}}  "
            f"{cols[3]:>{anchos[3]}}  "
            f"{cols[4]:<{anchos[4]}}"
        )

    lineas.append(render_fila(encabezados))
    separador = "  " + "  ".join("-" * ancho for ancho in anchos)
    lineas.append(separador)
    for fila in filas:
        lineas.append(render_fila(fila))
    lineas.append(separador)
    lineas.append(render_fila(fila_total))

    lineas.append("")
    lineas.append("3. TRANSFERENCIAS SUGERIDAS PARA SALDAR CUENTAS")
    lineas.append("------------------------------------------------------------------------")
    if not resultado.transferencias:
        lineas.append("  Todas las cuentas están saldadas ($0.00 MXN). No se requieren pagos.")
    else:
        for t in resultado.transferencias:
            lineas.append(f"  -> {t.de} le paga a {t.para}: {formatear_mxn(t.monto)}")
            lineas.append(f"     {_detalle_cobro_transferencia(t)}")

    return "\n".join(lineas)


def _decimal_a_numero(valor: Decimal) -> float:
    return float(valor.quantize(Decimal("0.01")))


def resultado_a_dict(resultado: SettlementResult) -> dict[str, object]:
    return {
        "moneda": resultado.moneda,
        "participantes": list(resultado.participantes),
        "metodos_pago": {
            persona: {
                "metodo": info.metodo,
                "banco": info.banco,
                "cuenta": info.cuenta,
            }
            for persona, info in resultado.metodos_pago.items()
        },
        "total_gastos": _decimal_a_numero(resultado.total_gastos),
        "cuadra": resultado.cuadra,
        "desglose_gastos": [
            {
                "indice": item.indice,
                "concepto": item.concepto,
                "pagado_por": item.pagado_por,
                "monto": _decimal_a_numero(item.monto),
                "participantes_activos": list(item.participantes_activos),
                "excluidos": list(item.excluidos),
                "cuotas": {
                    persona: _decimal_a_numero(cuota) for persona, cuota in item.cuotas.items()
                },
                "centavos_residuales": _decimal_a_numero(item.centavos_residuales),
                "absorbido_por": item.absorbido_por,
            }
            for item in resultado.desglose_gastos
        ],
        "resumen_personas": [
            {
                "nombre": p.nombre,
                "pagado": _decimal_a_numero(p.pagado),
                "le_corresponde": _decimal_a_numero(p.le_corresponde),
                "saldo_neto": _decimal_a_numero(p.saldo_neto),
                "estado": p.estado,
                "metodo_pago": p.metodo_pago,
                "banco": p.banco,
                "cuenta": p.cuenta,
            }
            for p in resultado.resumen_personas
        ],
        "transferencias": [
            {
                "de": t.de,
                "para": t.para,
                "monto": _decimal_a_numero(t.monto),
                "metodo_pago": t.metodo_pago,
                "banco": t.banco,
                "cuenta": t.cuenta,
            }
            for t in resultado.transferencias
        ],
    }


def formatear_reporte_json(resultado: SettlementResult) -> str:
    return json.dumps(resultado_a_dict(resultado), ensure_ascii=False, indent=2)
