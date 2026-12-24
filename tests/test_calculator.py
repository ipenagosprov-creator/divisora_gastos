import unittest
from decimal import Decimal

from divisora_gastos.calculator import calcular_division, normalizar_monto
from divisora_gastos.models import Expense, ExpenseValidationError


class TestCalculator(unittest.TestCase):
    def test_division_equitativa_exacta(self) -> None:
        gastos = [
            Expense(pagado_por="Ana", monto=Decimal("450.00"), concepto="Cena"),
        ]
        resultado = calcular_division(gastos, participantes=["Ana", "Luis", "Carlos"])

        self.assertTrue(resultado.cuadra)
        self.assertEqual(resultado.total_gastos, Decimal("450.00"))

        saldos = {p.nombre: p.saldo_neto for p in resultado.resumen_personas}
        self.assertEqual(
            saldos,
            {
                "Ana": Decimal("300.00"),
                "Luis": Decimal("-150.00"),
                "Carlos": Decimal("-150.00"),
            },
        )
        self.assertEqual(len(resultado.transferencias), 2)
        self.assertEqual(resultado.transferencias[0].de, "Luis")
        self.assertEqual(resultado.transferencias[0].para, "Ana")
        self.assertEqual(resultado.transferencias[0].monto, Decimal("150.00"))
        self.assertEqual(resultado.transferencias[1].de, "Carlos")
        self.assertEqual(resultado.transferencias[1].para, "Ana")
        self.assertEqual(resultado.transferencias[1].monto, Decimal("150.00"))

    def test_centavos_residuales_absorbidos_por_pagador(self) -> None:
        gastos = [
            Expense(pagado_por="Luis", monto=Decimal("100.00"), concepto="Uber"),
        ]
        resultado = calcular_division(gastos, participantes=["Ana", "Luis", "Carlos"])

        desglose = resultado.desglose_gastos[0]
        self.assertEqual(desglose.centavos_residuales, Decimal("0.01"))
        self.assertEqual(desglose.absorbido_por, "Luis")
        self.assertEqual(
            desglose.cuotas,
            {
                "Ana": Decimal("33.33"),
                "Luis": Decimal("33.34"),
                "Carlos": Decimal("33.33"),
            },
        )
        self.assertEqual(sum(desglose.cuotas.values()), Decimal("100.00"))

        saldos = {p.nombre: p.saldo_neto for p in resultado.resumen_personas}
        self.assertEqual(
            saldos,
            {
                "Ana": Decimal("-33.33"),
                "Luis": Decimal("66.66"),
                "Carlos": Decimal("-33.33"),
            },
        )
        self.assertEqual(sum(saldos.values()), Decimal("0.00"))

    def test_multiples_centavos_residuales_entre_seis(self) -> None:
        participantes = ["P1", "P2", "P3", "P4", "P5", "P6"]
        gastos = [Expense(pagado_por="P3", monto=Decimal("100.00"), concepto="Botanas")]
        resultado = calcular_division(gastos, participantes=participantes)

        desglose = resultado.desglose_gastos[0]
        self.assertEqual(desglose.centavos_residuales, Decimal("0.04"))
        self.assertEqual(desglose.absorbido_por, "P3")
        self.assertEqual(desglose.cuotas["P3"], Decimal("16.70"))
        for persona in ("P1", "P2", "P4", "P5", "P6"):
            self.assertEqual(desglose.cuotas[persona], Decimal("16.66"))
        self.assertEqual(sum(desglose.cuotas.values()), Decimal("100.00"))
        self.assertTrue(resultado.cuadra)

    def test_pagador_excluido_transfiere_residuo_al_primer_activo(self) -> None:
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
        self.assertEqual(desglose.excluidos, ("Ana",))
        self.assertEqual(desglose.absorbido_por, "Luis")
        self.assertEqual(
            desglose.cuotas,
            {
                "Luis": Decimal("50.01"),
                "Carlos": Decimal("50.00"),
            },
        )

        resumen = {p.nombre: p for p in resultado.resumen_personas}
        self.assertEqual(resumen["Ana"].le_corresponde, Decimal("0.00"))
        self.assertEqual(resumen["Ana"].saldo_neto, Decimal("100.01"))
        self.assertEqual(resumen["Luis"].saldo_neto, Decimal("-50.01"))
        self.assertEqual(resumen["Carlos"].saldo_neto, Decimal("-50.00"))

    def test_inferencia_de_participantes_y_cuentas_saldadas(self) -> None:
        gastos = [
            Expense(pagado_por="Ana", monto=Decimal("50.00")),
            Expense(pagado_por="Luis", monto=Decimal("50.00")),
        ]
        resultado = calcular_division(gastos)

        self.assertEqual(resultado.participantes, ("Ana", "Luis"))
        self.assertEqual(resultado.transferencias, ())
        self.assertTrue(all(p.estado == "saldado" for p in resultado.resumen_personas))

    def test_montos_invalidos_lanzan_error(self) -> None:
        casos_invalidos = ["0", "-15.00", "10.123", "abc", True, "NaN", "Infinity"]
        for monto_invalido in casos_invalidos:
            with self.subTest(monto_invalido=monto_invalido):
                with self.assertRaises(ExpenseValidationError):
                    normalizar_monto(monto_invalido)

    def test_errores_de_integridad_en_participantes(self) -> None:
        with self.assertRaisesRegex(ExpenseValidationError, "no pertenece"):
            calcular_division(
                [Expense(pagado_por="Pedro", monto=Decimal("100.00"))],
                participantes=["Ana", "Luis"],
            )

        with self.assertRaisesRegex(ExpenseValidationError, "excluye a todos"):
            calcular_division(
                [Expense(pagado_por="Ana", monto=Decimal("100.00"), excluir=("Ana", "Luis"))],
                participantes=["Ana", "Luis"],
            )

        with self.assertRaisesRegex(ExpenseValidationError, "duplicado"):
            calcular_division(
                [Expense(pagado_por="Ana", monto=Decimal("100.00"))],
                participantes=["Ana", "Ana"],
            )


if __name__ == "__main__":
    unittest.main()
