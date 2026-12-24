import argparse
import sys
from collections.abc import Sequence

from .calculator import calcular_division
from .formatter import formatear_reporte_json, formatear_reporte_texto
from .models import ExpenseValidationError
from .parser import cargar_desde_archivo_json, parsear_argumentos_cli

CODIGO_EXITO = 0
CODIGO_ERROR_VALIDACION = 2


def construir_parser() -> argparse.ArgumentParser:
    epilog = (
        "Ejemplos de uso:\n"
        "  divisora-gastos -f examples/viaje_amigos.json\n"
        "  divisora-gastos -f examples/viaje_amigos.json --json\n"
        '  divisora-gastos -p "Ana,Luis,Carlos" '
        '-c "Ana:ambos:BBVA:012180001234567890" -c "Luis:efectivo" -c "Carlos:efectivo" '
        '-g "Ana:100:Tacos" -g "Luis:90:Uber:sin=Carlos"\n'
        '  divisora-gastos -g "Ana:300:Cena:entre=Ana,Luis" '
        '-c "Ana:transferencia:Banorte:072180009876543210" -c "Luis:efectivo" --json\n'
    )
    parser = argparse.ArgumentParser(
        prog="divisora-gastos",
        description=(
            "Calcula la división exacta de gastos en pesos mexicanos (MXN) a partir "
            "de un archivo JSON o argumentos de consola."
        ),
        epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "archivo_posicional",
        nargs="?",
        help="Ruta opcional a un archivo JSON de gastos (equivalente a --archivo).",
    )
    parser.add_argument(
        "-f",
        "--archivo",
        dest="archivo",
        help="Ruta al archivo JSON de entrada (use '-' para leer JSON desde stdin).",
    )
    parser.add_argument(
        "-p",
        "--participantes",
        action="append",
        help="Lista de participantes separados por coma (ej. 'Ana,Luis,Carlos').",
    )
    parser.add_argument(
        "-g",
        "--gasto",
        action="append",
        dest="gastos",
        help=(
            "Gasto individual en formato 'Pagador:Monto[:Concepto][:sin=P1,P2 | :entre=P1,P2]'. "
            "Se puede repetir múltiples veces."
        ),
    )
    parser.add_argument(
        "-c",
        "--cobro",
        action="append",
        dest="cobros",
        help=(
            "Preferencia de cobro por participante en formato 'Persona:efectivo' o "
            "'Persona:transferencia|ambos:Banco:CLABE18'. Obligatorio para cada participante."
        ),
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="salida_json",
        help="Imprime el resultado en formato JSON determinista.",
    )
    return parser


def _asegurar_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8")
            except Exception:
                pass


def ejecutar(argv: Sequence[str] | None = None, stdin_texto: str | None = None) -> int:
    _asegurar_utf8()
    parser = construir_parser()
    args = parser.parse_args(argv)

    if args.archivo and args.archivo_posicional:
        print(
            "Error: Especifique el archivo JSON solo una vez (posicional o con --archivo, no ambos).",
            file=sys.stderr,
        )
        return CODIGO_ERROR_VALIDACION

    ruta_json = args.archivo or args.archivo_posicional

    try:
        if ruta_json:
            if args.gastos or args.participantes or args.cobros:
                raise ExpenseValidationError(
                    "No combine un archivo JSON (--archivo) con argumentos de consola "
                    "(--gasto / --participantes / --cobro)."
                )
            texto_stdin = stdin_texto if stdin_texto is not None else (sys.stdin.read() if ruta_json == "-" else None)
            participantes, gastos, metodos_pago = cargar_desde_archivo_json(
                ruta_json, stdin_texto=texto_stdin
            )
        elif args.gastos or args.participantes or args.cobros:
            participantes, gastos, metodos_pago = parsear_argumentos_cli(
                args.participantes, args.gastos, args.cobros
            )
        else:
            parser.print_usage(sys.stderr)
            print(
                "Error: Debe proporcionar un archivo JSON (-f ruta.json) o al menos un gasto (-g ...) con sus métodos de cobro (-c ...).",
                file=sys.stderr,
            )
            return CODIGO_ERROR_VALIDACION

        resultado = calcular_division(
            gastos=gastos,
            participantes=participantes,
            metodos_pago=metodos_pago,
        )
    except ExpenseValidationError as exc:
        print(f"Error de validación: {exc}", file=sys.stderr)
        return CODIGO_ERROR_VALIDACION

    salida = (
        formatear_reporte_json(resultado)
        if args.salida_json
        else formatear_reporte_texto(resultado)
    )
    print(salida)
    return CODIGO_EXITO


def main() -> None:
    raise SystemExit(ejecutar())
