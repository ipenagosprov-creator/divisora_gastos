from decimal import Decimal

import pytest

from divisora_gastos.calculator import calcular_division, normalizar_monto
from divisora_gastos.models import Expense, ExpenseValidationError


def test_division_equitativa_exacta():
    gastos = [
        Expense(pagado_por="Ana", monto=Decimal("450.00"), concepto="Cena"),
    ]
    resultado = calcular_division(gastos, participantes=["Ana", "Luis", "Carlos"])

    assert resultado.cuadra is True
    assert resultado.total_gastos == Decimal("450.00")

    saldos = {p.nombre: p.saldo_neto for p in resultado.resumen_personas}
    assert saldos == {
        "Ana": Decimal("300.00"),
        "Luis": Decimal("-150.00"),
        "Carlos": Decimal("-150.00"),
    }
    assert len(resultado.transferencias) == 2
    assert resultado.transferencias[0].de == "Luis"
    assert resultado.transferencias[0].para == "Ana"
    assert resultado.transferencias[0].monto == Decimal("150.00")
    assert resultado.transferencias[1].de == "Carlos"
    assert resultado.transferencias[1].para == "Ana"
    assert resultado.transferencias[1].monto == Decimal("150.00")


def test_centavos_residuales_absorbidos_por_pagador():
    gastos = [
        Expense(pagado_por="Luis", monto=Decimal("100.00"), concepto="Uber"),
    ]
    resultado = calcular_division(gastos, participantes=["Ana", "Luis", "Carlos"])

    desglose = resultado.desglose_gastos[0]
    assert desglose.centavos_residuales == Decimal("0.01")
    assert desglose.absorbido_por == "Luis"
    assert desglose.cuotas == {
        "Ana": Decimal("33.33"),
        "Luis": Decimal("33.34"),
        "Carlos": Decimal("33.33"),
    }
    assert sum(desglose.cuotas.values()) == Decimal("100.00")

    saldos = {p.nombre: p.saldo_neto for p in resultado.resumen_personas}
    assert saldos == {
        "Ana": Decimal("-33.33"),
        "Luis": Decimal("66.66"),
        "Carlos": Decimal("-33.33"),
    }
    assert sum(saldos.values()) == Decimal("0.00")


def test_multiples_centavos_residuales_entre_seis():
    participantes = ["P1", "P2", "P3", "P4", "P5", "P6"]
    gastos = [Expense(pagado_por="P3", monto=Decimal("100.00"), concepto="Botanas")]
    resultado = calcular_division(gastos, participantes=participantes)

    desglose = resultado.desglose_gastos[0]
    assert desglose.centavos_residuales == Decimal("0.04")
    assert desglose.absorbido_por == "P3"
    assert desglose.cuotas["P3"] == Decimal("16.70")
    for p in ("P1", "P2", "P4", "P5", "P6"):
        assert desglose.cuotas[p] == Decimal("16.66")
    assert sum(desglose.cuotas.values()) == Decimal("100.00")
    assert resultado.cuadra is True


def test_pagador_excluido_transfiere_residuo_al_primer_activo():
    gastos = [
        Expense(
            pagado_por="Ana",
            monto=Decimal("100.01"),
            concepto="Taxi de Luis y Carlos",
            excluir=("Ana",),
        )
    ]
    resultado = calcular_division(gastos, participantes=["Ana", "Luis", "Carlos"])

    desglose = resultado.desglose_gastos[0]
    assert desglose.excluidos == ("Ana",)
    assert desglose.absorbido_por == "Luis"
    assert desglose.cuotas == {
        "Luis": Decimal("50.01"),
        "Carlos": Decimal("50.00"),
    }

    resumen = {p.nombre: p for p in resultado.resumen_personas}
    assert resumen["Ana"].le_corresponde == Decimal("0.00")
    assert resumen["Ana"].saldo_neto == Decimal("100.01")
    assert resumen["Luis"].saldo_neto == Decimal("-50.01")
    assert resumen["Carlos"].saldo_neto == Decimal("-50.00")


def test_inferencia_de_participantes_y_cuentas_saldadas():
    gastos = [
        Expense(pagado_por="Ana", monto=Decimal("50.00")),
        Expense(pagado_por="Luis", monto=Decimal("50.00")),
    ]
    resultado = calcular_division(gastos)

    assert resultado.participantes == ("Ana", "Luis")
    assert resultado.transferencias == ()
    assert all(p.estado == "saldado" for p in resultado.resumen_personas)


@pytest.mark.parametrize(
    "monto_invalido",
    ["0", "-15.00", "10.123", "abc", True, "NaN", "Infinity"],
)
def test_montos_invalidos_lanzan_error(monto_invalido):
    with pytest.raises(ExpenseValidationError):
        normalizar_monto(monto_invalido)


def test_errores_de_integridad_en_participantes():
    with pytest.raises(ExpenseValidationError, match="no pertenece"):
        calcular_division(
            [Expense(pagado_por="Pedro", monto=Decimal("100.00"))],
            participantes=["Ana", "Luis"],
        )

    with pytest.raises(ExpenseValidationError, match="excluye a todos"):
        calcular_division(
            [Expense(pagado_por="Ana", monto=Decimal("100.00"), excluir=("Ana", "Luis"))],
            participantes=["Ana", "Luis"],
        )

    with pytest.raises(ExpenseValidationError, match="duplicado"):
        calcular_division(
            [Expense(pagado_por="Ana", monto=Decimal("100.00"))],
            participantes=["Ana", "Ana"],
        )
