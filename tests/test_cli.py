import json
import subprocess
import sys
from pathlib import Path

from divisora_gastos.cli import CODIGO_ERROR_VALIDACION, CODIGO_EXITO, ejecutar

REPO_ROOT = Path(__file__).resolve().parents[1]
EJEMPLO_JSON = REPO_ROOT / "examples" / "viaje_amigos.json"


def test_cli_archivo_json_salida_texto(capsys):
    codigo = ejecutar(["-f", str(EJEMPLO_JSON)])
    captura = capsys.readouterr()

    assert codigo == CODIGO_EXITO
    assert "CALCULADORA DE DIVISIÓN DE GASTOS (MXN)" in captura.out
    assert "Excluidos: Sofía" in captura.out
    assert "Ajuste centavos: Luis absorbe +$0.01 MXN" in captura.out
    assert "CUADRA: SÍ" in captura.out
    assert captura.err == ""


def test_cli_archivo_json_salida_json(capsys):
    codigo = ejecutar([str(EJEMPLO_JSON), "--json"])
    captura = capsys.readouterr()

    assert codigo == CODIGO_EXITO
    datos = json.loads(captura.out)
    assert datos["moneda"] == "MXN"
    assert datos["cuadra"] is True
    assert datos["total_gastos"] == 950.0
    assert datos["participantes"] == ["Ana", "Luis", "Carlos", "Sofía"]

    saldos = {item["nombre"]: item["saldo_neto"] for item in datos["resumen_personas"]}
    assert saldos == {
        "Ana": 291.67,
        "Luis": -83.34,
        "Carlos": -58.33,
        "Sofía": -150.0,
    }

    pagos_totales = round(sum(t["monto"] for t in datos["transferencias"]), 2)
    assert pagos_totales == 291.67


def test_cli_argumentos_consola_con_exclusiones_y_subconjunto(capsys):
    codigo = ejecutar(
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
    captura = capsys.readouterr()

    assert codigo == CODIGO_EXITO
    datos = json.loads(captura.out)
    assert datos["cuadra"] is True
    assert datos["total_gastos"] == 250.0

    cuotas_gasto_1 = datos["desglose_gastos"][0]["cuotas"]
    assert cuotas_gasto_1 == {"Ana": 33.34, "Luis": 33.33, "Carlos": 33.33}

    cuotas_gasto_2 = datos["desglose_gastos"][1]["cuotas"]
    assert cuotas_gasto_2 == {"Ana": 45.0, "Luis": 45.0}
    assert datos["desglose_gastos"][1]["excluidos"] == ["Carlos"]

    cuotas_gasto_3 = datos["desglose_gastos"][2]["cuotas"]
    assert cuotas_gasto_3 == {"Ana": 30.0, "Carlos": 30.0}


def test_cli_lectura_desde_stdin(capsys):
    payload = json.dumps(
        {
            "gastos": [
                {"pagado_por": "Ana", "monto": "100.00", "concepto": "Pizza"},
                {"pagado_por": "Luis", "monto": 50, "excluir": ["Ana"]},
            ]
        }
    )
    codigo = ejecutar(["-f", "-", "--json"], stdin_texto=payload)
    captura = capsys.readouterr()

    assert codigo == CODIGO_EXITO
    datos = json.loads(captura.out)
    assert datos["participantes"] == ["Ana", "Luis"]
    assert datos["total_gastos"] == 150.0
    assert datos["cuadra"] is True


def test_cli_errores_retornan_codigo_2(capsys):
    assert ejecutar([]) == CODIGO_ERROR_VALIDACION
    assert ejecutar(["-f", str(EJEMPLO_JSON), "-g", "Ana:100"]) == CODIGO_ERROR_VALIDACION
    assert ejecutar(["-g", "FormatoInvalido"]) == CODIGO_ERROR_VALIDACION
    assert ejecutar(["-f", "-", "--json"], stdin_texto="{invalido") == CODIGO_ERROR_VALIDACION
    assert (
        ejecutar(
            ["-f", "-"],
            stdin_texto=json.dumps({"moneda": "USD", "gastos": [{"pagado_por": "Ana", "monto": 10}]}),
        )
        == CODIGO_ERROR_VALIDACION
    )
    captura = capsys.readouterr()
    assert "Error" in captura.err


def test_ejecucion_subproceso_modulo_python():
    proceso = subprocess.run(
        [sys.executable, "-m", "divisora_gastos", "-f", str(EJEMPLO_JSON), "--json"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proceso.returncode == CODIGO_EXITO
    datos = json.loads(proceso.stdout)
    assert datos["cuadra"] is True
