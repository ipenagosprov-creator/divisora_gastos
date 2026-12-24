import unittest
from decimal import Decimal

from divisora_gastos.calculator import calcular_division, normalizar_monto, validar_metodo_pago
from divisora_gastos.models import Expense, ExpenseValidationError, PaymentInfo


def _metodos_basicos(*nombres: str) -> dict[str, PaymentInfo]:
    return {nombre: PaymentInfo(metodo="efectivo") for nombre in nombres}


class TestCalculator(unittest.TestCase):
    def test_division_equitativa_exacta(self) -> None:
        gastos = [
            Expense(pagado_por="Ana", monto=Decimal("450.00"), concepto="Cena"),
        ]
        metodos = {
            "Ana": PaymentInfo(
                metodo="transferencia",
                banco="BBVA",
                cuenta="012180001234567890",
            ),
            "Luis": PaymentInfo(metodo="efectivo"),
            "Carlos": PaymentInfo(
                metodo="ambos",
                banco="Banorte",
                cuenta="072180009876543210",
            ),
        }
        resultado = calcular_division(
            gastos,
            participantes=["Ana", "Luis", "Carlos"],
            metodos_pago=metodos,
        )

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
        self.assertEqual(resultado.transferencias[0].metodo_pago, "transferencia")
        self.assertEqual(resultado.transferencias[0].banco, "BBVA")
        self.assertEqual(resultado.transferencias[0].cuenta, "012180001234567890")
        self.assertEqual(resultado.transferencias[1].de, "Carlos")
        self.assertEqual(resultado.transferencias[1].para, "Ana")
        self.assertEqual(resultado.transferencias[1].monto, Decimal("150.00"))
        self.assertEqual(resultado.transferencias[1].metodo_pago, "transferencia")
        self.assertEqual(resultado.transferencias[1].banco, "BBVA")
        self.assertEqual(resultado.transferencias[1].cuenta, "012180001234567890")

    def test_centavos_residuales_absorbidos_por_pagador(self) -> None:
        gastos = [
            Expense(pagado_por="Luis", monto=Decimal("100.00"), concepto="Uber"),
        ]
        participantes = ["Ana", "Luis", "Carlos"]
        resultado = calcular_division(
            gastos,
            participantes=participantes,
            metodos_pago=_metodos_basicos(*participantes),
        )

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
        resultado = calcular_division(
            gastos,
            participantes=participantes,
            metodos_pago=_metodos_basicos(*participantes),
        )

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
        participantes = ["Ana", "Luis", "Carlos"]
        resultado = calcular_division(
            gastos,
            participantes=participantes,
            metodos_pago=_metodos_basicos(*participantes),
        )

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
        resultado = calcular_division(
            gastos,
            metodos_pago=_metodos_basicos("Ana", "Luis"),
        )

        self.assertEqual(resultado.participantes, ("Ana", "Luis"))
        self.assertEqual(resultado.transferencias, ())
        self.assertTrue(all(p.estado == "saldado" for p in resultado.resumen_personas))

    def test_transferencias_propagan_efectivo_transferencia_y_ambos(self) -> None:
        gastos = [
            Expense(pagado_por="Ana", monto=Decimal("300.00")),
            Expense(pagado_por="Luis", monto=Decimal("300.00")),
            Expense(pagado_por="Carlos", monto=Decimal("300.00")),
            Expense(pagado_por="Sofía", monto=Decimal("100.00")),
        ]
        metodos = {
            "Ana": PaymentInfo(metodo="efectivo"),
            "Luis": PaymentInfo(
                metodo="Transferencia",
                banco="  BBVA México ",
                cuenta=" 012180001234567890 ",
            ),
            "Carlos": PaymentInfo(
                metodo="AMBOS",
                banco="Santander",
                cuenta="014180005555666677",
            ),
            "Sofía": PaymentInfo(metodo="efectivo"),
        }
        resultado = calcular_division(
            gastos,
            participantes=["Ana", "Luis", "Carlos", "Sofía"],
            metodos_pago=metodos,
        )

        por_acreedor = {t.para: t for t in resultado.transferencias}
        self.assertEqual(set(por_acreedor.keys()), {"Ana", "Luis", "Carlos"})

        self.assertEqual(por_acreedor["Ana"].metodo_pago, "efectivo")
        self.assertIsNone(por_acreedor["Ana"].banco)
        self.assertIsNone(por_acreedor["Ana"].cuenta)

        self.assertEqual(por_acreedor["Luis"].metodo_pago, "transferencia")
        self.assertEqual(por_acreedor["Luis"].banco, "BBVA México")
        self.assertEqual(por_acreedor["Luis"].cuenta, "012180001234567890")

        self.assertEqual(por_acreedor["Carlos"].metodo_pago, "ambos")
        self.assertEqual(por_acreedor["Carlos"].banco, "Santander")
        self.assertEqual(por_acreedor["Carlos"].cuenta, "014180005555666677")

    def test_montos_invalidos_lanzan_error(self) -> None:
        casos_invalidos = ["0", "-15.00", "10.123", "abc", True, "NaN", "Infinity"]
        for monto_invalido in casos_invalidos:
            with self.subTest(monto_invalido=monto_invalido):
                with self.assertRaises(ExpenseValidationError):
                    normalizar_monto(monto_invalido)

    def test_errores_de_integridad_en_participantes(self) -> None:
        metodos = _metodos_basicos("Ana", "Luis")
        with self.assertRaisesRegex(ExpenseValidationError, "no pertenece"):
            calcular_division(
                [Expense(pagado_por="Pedro", monto=Decimal("100.00"))],
                participantes=["Ana", "Luis"],
                metodos_pago=metodos,
            )

        with self.assertRaisesRegex(ExpenseValidationError, "excluye a todos"):
            calcular_division(
                [Expense(pagado_por="Ana", monto=Decimal("100.00"), excluir=("Ana", "Luis"))],
                participantes=["Ana", "Luis"],
                metodos_pago=metodos,
            )

        with self.assertRaisesRegex(ExpenseValidationError, "duplicado"):
            calcular_division(
                [Expense(pagado_por="Ana", monto=Decimal("100.00"))],
                participantes=["Ana", "Ana"],
                metodos_pago=metodos,
            )

    def test_errores_validacion_metodos_pago_y_clabe(self) -> None:
        gastos = [Expense(pagado_por="Ana", monto=Decimal("100.00"))]

        with self.assertRaisesRegex(ExpenseValidationError, "método de pago"):
            calcular_division(gastos, participantes=["Ana", "Luis"])

        with self.assertRaisesRegex(ExpenseValidationError, "Luis"):
            calcular_division(
                gastos,
                participantes=["Ana", "Luis"],
                metodos_pago={"Ana": PaymentInfo(metodo="efectivo")},
            )

        with self.assertRaisesRegex(ExpenseValidationError, "no pertenece"):
            calcular_division(
                gastos,
                participantes=["Ana", "Luis"],
                metodos_pago=_metodos_basicos("Ana", "Luis", "Pedro"),
            )

        with self.assertRaisesRegex(ExpenseValidationError, "duplicado"):
            calcular_division(
                gastos,
                participantes=["Ana", "Luis"],
                metodos_pago={
                    "Ana": PaymentInfo(metodo="efectivo"),
                    " Ana ": PaymentInfo(metodo="efectivo"),
                    "Luis": PaymentInfo(metodo="efectivo"),
                },
            )

        casos_cobro_invalidos = [
            PaymentInfo(metodo="cripto"),
            PaymentInfo(metodo="efectivo", banco="BBVA"),
            PaymentInfo(metodo="efectivo", cuenta="012180001234567890"),
            PaymentInfo(metodo="transferencia", banco="", cuenta="012180001234567890"),
            PaymentInfo(metodo="ambos", banco=None, cuenta="012180001234567890"),
            PaymentInfo(metodo="transferencia", banco="BBVA", cuenta=None),
            PaymentInfo(metodo="transferencia", banco="BBVA", cuenta="01218000123456789"),
            PaymentInfo(metodo="transferencia", banco="BBVA", cuenta="0121800012345678901"),
            PaymentInfo(metodo="transferencia", banco="BBVA", cuenta="01218000123456789A"),
            PaymentInfo(metodo="ambos", banco="BBVA", cuenta="0121 8000 1234 5678"),
            PaymentInfo(metodo="ambos", banco="BBVA", cuenta="٠١٢٣٤٥٦٧٨٩٠١٢٣٤٥٦٧"),
            PaymentInfo(metodo="transferencia", banco="BBVA", cuenta=12180001234567890),
        ]
        for info_invalida in casos_cobro_invalidos:
            with self.subTest(info_invalida=info_invalida):
                with self.assertRaises(ExpenseValidationError):
                    validar_metodo_pago(info_invalida, "prueba")


if __name__ == "__main__":
    unittest.main()
