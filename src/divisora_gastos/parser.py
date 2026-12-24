import json
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

from .calculator import MONEDA_MXN, normalizar_monto, validar_metodo_pago
from .models import METODOS_PAGO_VALIDOS, Expense, ExpenseValidationError, PaymentInfo

CAMPOS_RAIZ_PERMITIDOS = {"moneda", "participantes", "metodos_pago", "gastos"}
CAMPOS_GASTO_PERMITIDOS = {"pagado_por", "monto", "concepto", "participantes", "excluir"}
CAMPOS_METODO_PAGO_PERMITIDOS = {"metodo", "banco", "cuenta"}


def _validar_lista_nombres(valor: Any, contexto: str) -> tuple[str, ...]:
    if not isinstance(valor, list) or any(not isinstance(item, str) for item in valor):
        raise ExpenseValidationError(f"El campo '{contexto}' debe ser una lista de textos (nombres).")
    return tuple(item.strip() for item in valor)


def _parsear_gasto_dict(item: Any, indice: int) -> Expense:
    if not isinstance(item, dict):
        raise ExpenseValidationError(f"El gasto #{indice} debe ser un objeto JSON.")

    claves_desconocidas = set(item.keys()) - CAMPOS_GASTO_PERMITIDOS
    if claves_desconocidas:
        ordenadas = ", ".join(sorted(claves_desconocidas))
        permitidas = ", ".join(sorted(CAMPOS_GASTO_PERMITIDOS))
        raise ExpenseValidationError(
            f"Campos desconocidos en gasto #{indice}: {ordenadas}. Campos válidos: {permitidas}."
        )

    if "pagado_por" not in item:
        raise ExpenseValidationError(f"Falta el campo obligatorio 'pagado_por' en el gasto #{indice}.")
    if "monto" not in item:
        raise ExpenseValidationError(f"Falta el campo obligatorio 'monto' en el gasto #{indice}.")

    pagado_por = item["pagado_por"]
    if not isinstance(pagado_por, str) or not pagado_por.strip():
        raise ExpenseValidationError(f"'pagado_por' en el gasto #{indice} debe ser un nombre no vacío.")

    monto_raw = item["monto"]
    if not isinstance(monto_raw, (int, str, Decimal)) or isinstance(monto_raw, bool):
        raise ExpenseValidationError(
            f"'monto' en el gasto #{indice} debe ser un número o cadena numérica."
        )
    monto = normalizar_monto(monto_raw)

    concepto_raw = item.get("concepto", "")
    if concepto_raw is None:
        concepto_raw = ""
    if not isinstance(concepto_raw, str):
        raise ExpenseValidationError(f"'concepto' en el gasto #{indice} debe ser texto.")

    participantes: tuple[str, ...] | None = None
    if "participantes" in item and item["participantes"] is not None:
        participantes = _validar_lista_nombres(
            item["participantes"], f"gasto #{indice}.participantes"
        )

    excluir: tuple[str, ...] = ()
    if "excluir" in item and item["excluir"] is not None:
        excluir = _validar_lista_nombres(item["excluir"], f"gasto #{indice}.excluir")

    return Expense(
        pagado_por=pagado_por.strip(),
        monto=monto,
        concepto=concepto_raw.strip(),
        participantes=participantes,
        excluir=excluir,
    )


def _parsear_metodos_pago_dict(valor: Any) -> dict[str, PaymentInfo]:
    if not isinstance(valor, dict) or not valor:
        raise ExpenseValidationError(
            "El campo 'metodos_pago' debe ser un objeto JSON no vacío mapeado por participante."
        )

    resultado: dict[str, PaymentInfo] = {}
    for persona_raw, item in valor.items():
        if not isinstance(persona_raw, str) or not persona_raw.strip():
            raise ExpenseValidationError(
                "Las claves de 'metodos_pago' deben ser nombres de participantes no vacíos."
            )
        persona = persona_raw.strip()
        if persona in resultado:
            raise ExpenseValidationError(
                f"Participante duplicado '{persona}' en 'metodos_pago'."
            )
        if not isinstance(item, dict):
            raise ExpenseValidationError(
                f"La configuración de cobro para '{persona}' en 'metodos_pago' debe ser un objeto JSON."
            )

        claves_desconocidas = set(item.keys()) - CAMPOS_METODO_PAGO_PERMITIDOS
        if claves_desconocidas:
            ordenadas = ", ".join(sorted(claves_desconocidas))
            permitidas = ", ".join(sorted(CAMPOS_METODO_PAGO_PERMITIDOS))
            raise ExpenseValidationError(
                f"Campos desconocidos en metodos_pago['{persona}']: {ordenadas}. "
                f"Campos válidos: {permitidas}."
            )

        if "metodo" not in item:
            raise ExpenseValidationError(
                f"Falta el campo obligatorio 'metodo' en metodos_pago['{persona}']."
            )

        resultado[persona] = validar_metodo_pago(
            PaymentInfo(
                metodo=item["metodo"],
                banco=item.get("banco"),
                cuenta=item.get("cuenta"),
            ),
            f"metodos_pago['{persona}']",
        )
    return resultado


def parsear_json_texto(
    contenido: str,
) -> tuple[list[str] | None, list[Expense], dict[str, PaymentInfo]]:
    try:
        datos = json.loads(contenido, parse_float=Decimal)
    except json.JSONDecodeError as exc:
        raise ExpenseValidationError(
            f"Archivo JSON inválido en línea {exc.lineno}, columna {exc.colno}: {exc.msg}."
        ) from exc

    if not isinstance(datos, dict):
        raise ExpenseValidationError(
            "La raíz del JSON debe ser un objeto con los campos 'gastos' y 'metodos_pago'."
        )

    claves_extra = set(datos.keys()) - CAMPOS_RAIZ_PERMITIDOS
    if claves_extra:
        ordenadas = ", ".join(sorted(claves_extra))
        permitidas = ", ".join(sorted(CAMPOS_RAIZ_PERMITIDOS))
        raise ExpenseValidationError(
            f"Campos desconocidos en la raíz del JSON: {ordenadas}. Campos válidos: {permitidas}."
        )

    moneda = datos.get("moneda", MONEDA_MXN)
    if not isinstance(moneda, str) or moneda.strip().upper() != MONEDA_MXN:
        raise ExpenseValidationError(
            f"Moneda no soportada: {moneda!r}. Solo se admite '{MONEDA_MXN}'."
        )

    if "gastos" not in datos or not isinstance(datos["gastos"], list):
        raise ExpenseValidationError("El JSON debe incluir una lista en el campo 'gastos'.")
    gastos_raw = datos["gastos"]

    if "metodos_pago" not in datos:
        raise ExpenseValidationError("El JSON debe incluir el campo obligatorio 'metodos_pago'.")
    metodos_pago = _parsear_metodos_pago_dict(datos["metodos_pago"])

    if "participantes" in datos and datos["participantes"] is not None:
        participantes: list[str] | None = list(
            _validar_lista_nombres(datos["participantes"], "participantes")
        )
    else:
        participantes = None

    if not gastos_raw:
        raise ExpenseValidationError("La lista 'gastos' debe contener al menos un gasto.")

    gastos = [_parsear_gasto_dict(item, idx) for idx, item in enumerate(gastos_raw, start=1)]
    return participantes, gastos, metodos_pago


def cargar_desde_archivo_json(
    ruta: str | Path, stdin_texto: str | None = None
) -> tuple[list[str] | None, list[Expense], dict[str, PaymentInfo]]:
    if str(ruta) == "-":
        if stdin_texto is None:
            raise ExpenseValidationError("No se recibió contenido por la entrada estándar (stdin).")
        return parsear_json_texto(stdin_texto)

    archivo = Path(ruta)
    if not archivo.exists():
        raise ExpenseValidationError(f"No se encontró el archivo JSON: {archivo}")
    if not archivo.is_file():
        raise ExpenseValidationError(f"La ruta especificada no es un archivo válido: {archivo}")

    try:
        contenido = archivo.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ExpenseValidationError(f"No se pudo leer el archivo {archivo}: {exc}") from exc

    return parsear_json_texto(contenido)


def _dividir_csv_nombres(cadena: str, contexto: str) -> list[str]:
    partes = [p.strip() for p in cadena.split(",")]
    if not cadena.strip() or any(not p for p in partes):
        raise ExpenseValidationError(
            f"Lista de nombres inválida en {contexto}: {cadena!r}. Use nombres separados por coma."
        )
    return partes


def parsear_gasto_cli(expresion: str, indice: int) -> Expense:
    partes = expresion.split(":")
    if len(partes) < 2:
        raise ExpenseValidationError(
            f"Formato inválido en --gasto #{indice} ({expresion!r}). "
            "Use 'Pagador:Monto[:Concepto][:sin=P1,P2 | :entre=P1,P2]'."
        )

    pagador = partes[0].strip()
    if not pagador:
        raise ExpenseValidationError(f"El pagador no puede estar vacío en --gasto #{indice}.")

    monto_texto = partes[1].strip().replace("$", "").replace(",", "")
    monto = normalizar_monto(monto_texto)

    concepto_partes: list[str] = []
    participantes: tuple[str, ...] | None = None
    excluir: list[str] = []

    for segmento in partes[2:]:
        seg_limpio = segmento.strip()
        if not seg_limpio:
            continue
        prefijo, separador, valor = seg_limpio.partition("=")
        clave = prefijo.strip().lower()
        if separador == "=" and clave in {"sin", "excluir", "entre", "participantes"}:
            nombres = _dividir_csv_nombres(valor, f"--gasto #{indice} ({clave})")
            if clave in {"sin", "excluir"}:
                excluir.extend(nombres)
            else:
                if participantes is not None:
                    raise ExpenseValidationError(
                        f"No puede definir '{clave}=' más de una vez en --gasto #{indice}."
                    )
                participantes = tuple(nombres)
        else:
            concepto_partes.append(seg_limpio)

    concepto = ":".join(concepto_partes).strip()
    return Expense(
        pagado_por=pagador,
        monto=monto,
        concepto=concepto,
        participantes=participantes,
        excluir=tuple(excluir),
    )


def parsear_cobro_cli(expresion: str, indice: int) -> tuple[str, PaymentInfo]:
    partes = expresion.split(":")
    if len(partes) < 2:
        raise ExpenseValidationError(
            f"Formato inválido en --cobro #{indice} ({expresion!r}). "
            "Use 'Persona:efectivo' o 'Persona:transferencia|ambos:Banco:CLABE18'."
        )

    persona = partes[0].strip()
    if not persona:
        raise ExpenseValidationError(
            f"El nombre del participante no puede estar vacío en --cobro #{indice}."
        )

    metodo = partes[1].strip().lower()
    if metodo not in METODOS_PAGO_VALIDOS:
        opciones = ", ".join(METODOS_PAGO_VALIDOS)
        raise ExpenseValidationError(
            f"Método de cobro inválido en --cobro #{indice}: {partes[1].strip()!r}. "
            f"Opciones válidas: {opciones}."
        )

    if metodo == "efectivo":
        if len(partes) != 2:
            raise ExpenseValidationError(
                f"Formato inválido en --cobro #{indice} ({expresion!r}). "
                "Para 'efectivo' use exactamente 'Persona:efectivo' sin banco ni cuenta."
            )
        return persona, validar_metodo_pago(
            PaymentInfo(metodo="efectivo"), f"--cobro #{indice} ({persona})"
        )

    if len(partes) != 4:
        raise ExpenseValidationError(
            f"Formato inválido en --cobro #{indice} ({expresion!r}). "
            f"Para '{metodo}' use 'Persona:{metodo}:Banco:CLABE18'."
        )

    banco = partes[2].strip()
    cuenta = partes[3].strip()
    return persona, validar_metodo_pago(
        PaymentInfo(metodo=metodo, banco=banco, cuenta=cuenta),
        f"--cobro #{indice} ({persona})",
    )


def parsear_argumentos_cli(
    participantes_raw: Sequence[str] | None,
    gastos_raw: Sequence[str] | None,
    cobros_raw: Sequence[str] | None = None,
) -> tuple[list[str] | None, list[Expense], dict[str, PaymentInfo]]:
    participantes: list[str] | None = None
    if participantes_raw:
        acumulados: list[str] = []
        for bloque in participantes_raw:
            acumulados.extend(_dividir_csv_nombres(bloque, "--participantes"))
        participantes = acumulados

    if not gastos_raw:
        raise ExpenseValidationError("Debe indicar al menos un gasto mediante --gasto / -g.")

    if not cobros_raw:
        raise ExpenseValidationError(
            "Debe indicar el método de cobro de cada participante mediante --cobro / -c."
        )

    gastos = [parsear_gasto_cli(exp, idx) for idx, exp in enumerate(gastos_raw, start=1)]

    metodos_pago: dict[str, PaymentInfo] = {}
    for idx, exp in enumerate(cobros_raw, start=1):
        persona, info = parsear_cobro_cli(exp, idx)
        if persona in metodos_pago:
            raise ExpenseValidationError(
                f"Método de cobro duplicado para '{persona}' en --cobro."
            )
        metodos_pago[persona] = info

    return participantes, gastos, metodos_pago
