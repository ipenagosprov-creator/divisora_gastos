import contextlib
import io
import json
import os
import subprocess
import sys
import unittest
from collections.abc import Sequence
from pathlib import Path

from divisora_gastos.cli import CODIGO_ERROR_VALIDACION, CODIGO_EXITO, ejecutar

REPO_ROOT = Path(__file__).resolve().parents[1]
EJEMPLO_JSON = REPO_ROOT / "examples" / "viaje_amigos.json"


class TestCLI(unittest.TestCase):
    def _ejecutar_cli(
        self, argv: Sequence[str], stdin_texto: str | None = None
    ) -> tuple[int, str, str]:
        salida = io.StringIO()
        error = io.StringIO()
        with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(error):
            codigo = ejecutar(argv, stdin_texto=stdin_texto)
        return codigo, salida.getvalue(), error.getvalue()

    def _entorno_subproceso(self) -> dict[str, str]:
        env = os.environ.copy()
        ruta_src = str(REPO_ROOT / "src")
        existente = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{ruta_src}{os.pathsep}{existente}" if existente else ruta_src
        return env

    def test_cli_archivo_json_salida_texto(self) -> None:
        codigo, out, err = self._ejecutar_cli(["-f", str(EJEMPLO_JSON)])

        self.assertEqual(codigo, CODIGO_EXITO)
        self.assertIn("CALCULADORA DE DIVISIÓN DE GASTOS (MXN)", out)
        self.assertIn("Excluidos: Sofía", out)
        self.assertIn("Ajuste centavos: Luis absorbe +$0.01 MXN", out)
        self.assertIn("CUADRA: SÍ", out)
        self.assertIn(
            "Método: Efectivo o transferencia bancaria | Banco: BBVA | Cuenta (CLABE): 012180001234567890",
            out,
        )
        self.assertEqual(err, "")

    def test_cli_archivo_json_salida_json(self) -> None:
        codigo, out, err = self._ejecutar_cli([str(EJEMPLO_JSON), "--json"])

        self.assertEqual(codigo, CODIGO_EXITO)
        self.assertEqual(err, "")
        datos = json.loads(out)
        self.assertEqual(datos["moneda"], "MXN")
        self.assertTrue(datos["cuadra"])
        self.assertEqual(datos["total_gastos"], 950.0)
        self.assertEqual(datos["participantes"], ["Ana", "Luis", "Carlos", "Sofía"])
        self.assertEqual(
            datos["metodos_pago"]["Ana"],
            {"metodo": "ambos", "banco": "BBVA", "cuenta": "012180001234567890"},
        )
        self.assertEqual(
            datos["metodos_pago"]["Carlos"],
            {"metodo": "efectivo", "banco": None, "cuenta": None},
        )

        saldos = {item["nombre"]: item["saldo_neto"] for item in datos["resumen_personas"]}
        self.assertEqual(
            saldos,
            {
                "Ana": 291.67,
                "Luis": -83.34,
                "Carlos": -58.33,
                "Sofía": -150.0,
            },
        )

        pagos_totales = round(sum(t["monto"] for t in datos["transferencias"]), 2)
        self.assertEqual(pagos_totales, 291.67)
        for transferencia in datos["transferencias"]:
            self.assertEqual(transferencia["para"], "Ana")
            self.assertEqual(transferencia["metodo_pago"], "ambos")
            self.assertEqual(transferencia["banco"], "BBVA")
            self.assertEqual(transferencia["cuenta"], "012180001234567890")

    def test_cli_argumentos_consola_con_exclusiones_y_subconjunto(self) -> None:
        codigo, out, _ = self._ejecutar_cli(
            [
                "-p",
                "Ana,Luis,Carlos",
                "-c",
                "Ana:ambos:BBVA:012180001234567890",
                "-c",
                "Luis:transferencia:Banorte:072180009876543210",
                "-c",
                "Carlos:efectivo",
                "-g",
                "Ana:100:Tacos",
                "-g",
                "Luis:90:Uber:sin=Carlos",
                "-g",
                "Carlos:60:Postre:entre=Ana,Carlos",
                "--json",
            ]
        )

        self.assertEqual(codigo, CODIGO_EXITO)
        datos = json.loads(out)
        self.assertTrue(datos["cuadra"])
        self.assertEqual(datos["total_gastos"], 250.0)

        cuotas_gasto_1 = datos["desglose_gastos"][0]["cuotas"]
        self.assertEqual(cuotas_gasto_1, {"Ana": 33.34, "Luis": 33.33, "Carlos": 33.33})

        cuotas_gasto_2 = datos["desglose_gastos"][1]["cuotas"]
        self.assertEqual(cuotas_gasto_2, {"Ana": 45.0, "Luis": 45.0})
        self.assertEqual(datos["desglose_gastos"][1]["excluidos"], ["Carlos"])

        cuotas_gasto_3 = datos["desglose_gastos"][2]["cuotas"]
        self.assertEqual(cuotas_gasto_3, {"Ana": 30.0, "Carlos": 30.0})

        por_acreedor = {t["para"]: t for t in datos["transferencias"]}
        self.assertEqual(por_acreedor["Luis"]["metodo_pago"], "transferencia")
        self.assertEqual(por_acreedor["Luis"]["banco"], "Banorte")
        self.assertEqual(por_acreedor["Luis"]["cuenta"], "072180009876543210")

    def test_cli_reporte_texto_efectivo_y_transferencia(self) -> None:
        codigo, out, err = self._ejecutar_cli(
            [
                "-g",
                "Ana:200:Comida:entre=Ana,Luis,Carlos",
                "-g",
                "Luis:200:Bebidas:entre=Ana,Luis,Carlos",
                "-c",
                "Ana:efectivo",
                "-c",
                "Luis:transferencia:Nu México:638180001234567890",
                "-c",
                "Carlos:efectivo",
            ]
        )
        self.assertEqual(codigo, CODIGO_EXITO)
        self.assertEqual(err, "")
        self.assertIn("Método: Efectivo", out)
        self.assertIn(
            "Método: Transferencia bancaria | Banco: Nu México | Cuenta (CLABE): 638180001234567890",
            out,
        )

    def test_cli_lectura_desde_stdin(self) -> None:
        payload = json.dumps(
            {
                "metodos_pago": {
                    "Ana": {
                        "metodo": "transferencia",
                        "banco": "BBVA",
                        "cuenta": "012180001234567890",
                    },
                    "Luis": {"metodo": "efectivo"},
                },
                "gastos": [
                    {"pagado_por": "Ana", "monto": "100.00", "concepto": "Pizza"},
                    {"pagado_por": "Luis", "monto": 50, "excluir": ["Ana"]},
                ],
            }
        )
        codigo, out, _ = self._ejecutar_cli(["-f", "-", "--json"], stdin_texto=payload)

        self.assertEqual(codigo, CODIGO_EXITO)
        datos = json.loads(out)
        self.assertEqual(datos["participantes"], ["Ana", "Luis"])
        self.assertEqual(datos["total_gastos"], 150.0)
        self.assertTrue(datos["cuadra"])
        self.assertEqual(datos["transferencias"][0]["para"], "Ana")
        self.assertEqual(datos["transferencias"][0]["banco"], "BBVA")
        self.assertEqual(datos["transferencias"][0]["cuenta"], "012180001234567890")

    def test_cli_errores_retornan_codigo_2(self) -> None:
        self.assertEqual(self._ejecutar_cli([])[0], CODIGO_ERROR_VALIDACION)
        self.assertEqual(
            self._ejecutar_cli(["-f", str(EJEMPLO_JSON), "-g", "Ana:100"])[0],
            CODIGO_ERROR_VALIDACION,
        )
        self.assertEqual(
            self._ejecutar_cli(["-f", str(EJEMPLO_JSON), "-c", "Ana:efectivo"])[0],
            CODIGO_ERROR_VALIDACION,
        )
        self.assertEqual(
            self._ejecutar_cli(["-g", "Ana:100:Tacos"])[0],
            CODIGO_ERROR_VALIDACION,
        )
        self.assertEqual(
            self._ejecutar_cli(["-g", "FormatoInvalido", "-c", "Ana:efectivo"])[0],
            CODIGO_ERROR_VALIDACION,
        )
        for cobro_invalido in (
            "Ana",
            "Ana:cripto",
            "Ana:efectivo:BBVA:012180001234567890",
            "Ana:transferencia:BBVA",
            "Ana:transferencia:BBVA:12345",
            "Ana:ambos::012180001234567890",
        ):
            with self.subTest(cobro_invalido=cobro_invalido):
                self.assertEqual(
                    self._ejecutar_cli(["-g", "Ana:100", "-c", cobro_invalido])[0],
                    CODIGO_ERROR_VALIDACION,
                )
        self.assertEqual(
            self._ejecutar_cli(
                ["-g", "Ana:100", "-c", "Ana:efectivo", "-c", "Ana:efectivo"]
            )[0],
            CODIGO_ERROR_VALIDACION,
        )
        self.assertEqual(
            self._ejecutar_cli(["-f", "-", "--json"], stdin_texto="{invalido")[0],
            CODIGO_ERROR_VALIDACION,
        )
        self.assertEqual(
            self._ejecutar_cli(
                ["-f", "-"],
                stdin_texto=json.dumps([{"pagado_por": "Ana", "monto": 10}]),
            )[0],
            CODIGO_ERROR_VALIDACION,
        )
        self.assertEqual(
            self._ejecutar_cli(
                ["-f", "-"],
                stdin_texto=json.dumps({"gastos": [{"pagado_por": "Ana", "monto": 10}]}),
            )[0],
            CODIGO_ERROR_VALIDACION,
        )
        self.assertEqual(
            self._ejecutar_cli(
                ["-f", "-"],
                stdin_texto=json.dumps(
                    {
                        "metodos_pago": {
                            "Ana": {
                                "metodo": "transferencia",
                                "banco": "BBVA",
                                "cuenta": 12180001234567890,
                            }
                        },
                        "gastos": [{"pagado_por": "Ana", "monto": 10}],
                    }
                ),
            )[0],
            CODIGO_ERROR_VALIDACION,
        )
        codigo, _, err = self._ejecutar_cli(
            ["-f", "-"],
            stdin_texto=json.dumps(
                {
                    "moneda": "USD",
                    "metodos_pago": {"Ana": {"metodo": "efectivo"}},
                    "gastos": [{"pagado_por": "Ana", "monto": 10}],
                }
            ),
        )
        self.assertEqual(codigo, CODIGO_ERROR_VALIDACION)
        self.assertIn("Error", err)

    def test_ejecucion_subproceso_modulo_python_valido_e_invalido(self) -> None:
        proceso_ok = subprocess.run(
            [sys.executable, "-m", "divisora_gastos", "-f", str(EJEMPLO_JSON), "--json"],
            cwd=REPO_ROOT,
            env=self._entorno_subproceso(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proceso_ok.returncode, CODIGO_EXITO)
        datos = json.loads(proceso_ok.stdout)
        self.assertTrue(datos["cuadra"])
        self.assertIn("Sofía", datos["participantes"])

        proceso_error = subprocess.run(
            [
                sys.executable,
                "-m",
                "divisora_gastos",
                "-g",
                "Ana:-50:Error",
                "-c",
                "Ana:efectivo",
            ],
            cwd=REPO_ROOT,
            env=self._entorno_subproceso(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proceso_error.returncode, CODIGO_ERROR_VALIDACION)
        self.assertEqual(proceso_error.stdout, "")
        self.assertIn("Error", proceso_error.stderr)


if __name__ == "__main__":
    unittest.main()
