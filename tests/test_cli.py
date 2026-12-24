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

    def test_cli_argumentos_consola_con_exclusiones_y_subconjunto(self) -> None:
        codigo, out, _ = self._ejecutar_cli(
            [
                "-p",
                "Ana,Luis,Carlos",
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

    def test_cli_lectura_desde_stdin(self) -> None:
        payload = json.dumps(
            {
                "gastos": [
                    {"pagado_por": "Ana", "monto": "100.00", "concepto": "Pizza"},
                    {"pagado_por": "Luis", "monto": 50, "excluir": ["Ana"]},
                ]
            }
        )
        codigo, out, _ = self._ejecutar_cli(["-f", "-", "--json"], stdin_texto=payload)

        self.assertEqual(codigo, CODIGO_EXITO)
        datos = json.loads(out)
        self.assertEqual(datos["participantes"], ["Ana", "Luis"])
        self.assertEqual(datos["total_gastos"], 150.0)
        self.assertTrue(datos["cuadra"])

    def test_cli_errores_retornan_codigo_2(self) -> None:
        self.assertEqual(self._ejecutar_cli([])[0], CODIGO_ERROR_VALIDACION)
        self.assertEqual(
            self._ejecutar_cli(["-f", str(EJEMPLO_JSON), "-g", "Ana:100"])[0],
            CODIGO_ERROR_VALIDACION,
        )
        self.assertEqual(
            self._ejecutar_cli(["-g", "FormatoInvalido"])[0],
            CODIGO_ERROR_VALIDACION,
        )
        self.assertEqual(
            self._ejecutar_cli(["-f", "-", "--json"], stdin_texto="{invalido")[0],
            CODIGO_ERROR_VALIDACION,
        )
        codigo, _, err = self._ejecutar_cli(
            ["-f", "-"],
            stdin_texto=json.dumps(
                {"moneda": "USD", "gastos": [{"pagado_por": "Ana", "monto": 10}]}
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
            [sys.executable, "-m", "divisora_gastos", "-g", "Ana:-50:Error"],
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
