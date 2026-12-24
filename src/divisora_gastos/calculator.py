from collections.abc import Sequence
from decimal import Decimal, InvalidOperation

from .models import (
    Expense,
    ExpenseBreakdown,
    ExpenseValidationError,
    PersonSummary,
    SettlementResult,
    Transfer,
)

CENTAVO = Decimal("0.01")
MONEDA_MXN = "MXN"


def normalizar_monto(valor: Decimal | int | str) -> Decimal:
    if isinstance(valor, bool):
        raise ExpenseValidationError("El monto no puede ser un valor booleano.")
    try:
        monto = valor if isinstance(valor, Decimal) else Decimal(str(valor).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ExpenseValidationError(f"Monto inválido: {valor!r}.") from exc

    if not monto.is_finite():
        raise ExpenseValidationError(f"El monto debe ser un número finito: {valor!r}.")
    if monto <= Decimal("0.00"):
        raise ExpenseValidationError(f"El monto debe ser mayor a $0.00 MXN (recibido: {monto}).")

    cuantizado = monto.quantize(CENTAVO)
    if cuantizado != monto:
        raise ExpenseValidationError(
            f"El monto {monto} tiene más de 2 decimales; solo se admiten centavos exactos de MXN."
        )
    return cuantizado


def _a_centavos(monto: Decimal) -> int:
    cuantizado = normalizar_monto(monto)
    return int((cuantizado * 100).to_integral_exact())


def _de_centavos(centavos: int) -> Decimal:
    return (Decimal(centavos) / Decimal(100)).quantize(CENTAVO)


def _limpiar_nombre(nombre: str, contexto: str) -> str:
    if not isinstance(nombre, str):
        raise ExpenseValidationError(f"Nombre inválido en {contexto}: se esperaba texto.")
    limpio = nombre.strip()
    if not limpio:
        raise ExpenseValidationError(f"El nombre en {contexto} no puede estar vacío.")
    return limpio


def _deduplicar_ordenado(nombres: Sequence[str], contexto: str, permitir_duplicados: bool = False) -> list[str]:
    resultado: list[str] = []
    vistos: set[str] = set()
    for nombre in nombres:
        limpio = _limpiar_nombre(nombre, contexto)
        if limpio in vistos:
            if not permitir_duplicados:
                raise ExpenseValidationError(f"Participante duplicado '{limpio}' en {contexto}.")
            continue
        vistos.add(limpio)
        resultado.append(limpio)
    return resultado


def _resolver_participantes_grupo(
    gastos: Sequence[Expense], participantes: Sequence[str] | None
) -> list[str]:
    if participantes is not None:
        grupo = _deduplicar_ordenado(participantes, "lista de participantes")
        if not grupo:
            raise ExpenseValidationError("La lista de participantes no puede estar vacía.")
        conjunto_grupo = set(grupo)
        for idx, gasto in enumerate(gastos, start=1):
            pagador = _limpiar_nombre(gasto.pagado_por, f"gasto #{idx} (pagado_por)")
            if pagador not in conjunto_grupo:
                raise ExpenseValidationError(
                    f"En el gasto #{idx}, '{pagador}' no pertenece a la lista de participantes registrada."
                )
            if gasto.participantes is not None:
                for p in gasto.participantes:
                    limpio = _limpiar_nombre(p, f"gasto #{idx} (participantes)")
                    if limpio not in conjunto_grupo:
                        raise ExpenseValidationError(
                            f"En el gasto #{idx}, el participante '{limpio}' no pertenece al grupo."
                        )
            for p in gasto.excluir:
                limpio = _limpiar_nombre(p, f"gasto #{idx} (excluir)")
                if limpio not in conjunto_grupo:
                    raise ExpenseValidationError(
                        f"En el gasto #{idx}, la persona excluida '{limpio}' no pertenece al grupo."
                    )
        return grupo

    inferidos: list[str] = []
    vistos: set[str] = set()

    def registrar(nombre: str, contexto: str) -> None:
        limpio = _limpiar_nombre(nombre, contexto)
        if limpio not in vistos:
            vistos.add(limpio)
            inferidos.append(limpio)

    for idx, gasto in enumerate(gastos, start=1):
        registrar(gasto.pagado_por, f"gasto #{idx} (pagado_por)")
        if gasto.participantes is not None:
            for p in gasto.participantes:
                registrar(p, f"gasto #{idx} (participantes)")
        for p in gasto.excluir:
            registrar(p, f"gasto #{idx} (excluir)")

    if not inferidos:
        raise ExpenseValidationError("Se requiere al menos un participante o un gasto para calcular.")
    return inferidos


def _calcular_transferencias(
    grupo: Sequence[str], saldos_centavos: dict[str, int]
) -> tuple[Transfer, ...]:
    orden_indice = {nombre: idx for idx, nombre in enumerate(grupo)}
    deudores = [
        [orden_indice[nombre], nombre, -centavos]
        for nombre in grupo
        if (centavos := saldos_centavos[nombre]) < 0
    ]
    acreedores = [
        [orden_indice[nombre], nombre, centavos]
        for nombre in grupo
        if (centavos := saldos_centavos[nombre]) > 0
    ]

    transferencias: list[Transfer] = []
    while deudores and acreedores:
        deudores.sort(key=lambda item: (-item[2], item[0]))
        acreedores.sort(key=lambda item: (-item[2], item[0]))

        deudor = deudores[0]
        acreedor = acreedores[0]
        pago_centavos = min(deudor[2], acreedor[2])

        transferencias.append(
            Transfer(
                de=deudor[1],
                para=acreedor[1],
                monto=_de_centavos(pago_centavos),
            )
        )

        deudor[2] -= pago_centavos
        acreedor[2] -= pago_centavos

        if deudor[2] == 0:
            deudores.pop(0)
        if acreedor[2] == 0:
            acreedores.pop(0)

    return tuple(transferencias)


def calcular_division(
    gastos: Sequence[Expense],
    participantes: Sequence[str] | None = None,
) -> SettlementResult:
    if not gastos and not participantes:
        raise ExpenseValidationError("Debe proporcionar al menos un gasto o una lista de participantes.")

    grupo = _resolver_participantes_grupo(gastos, participantes)
    pagado_centavos = {persona: 0 for persona in grupo}
    corresponde_centavos = {persona: 0 for persona in grupo}
    desglose: list[ExpenseBreakdown] = []
    total_gastos_centavos = 0

    for idx, gasto in enumerate(gastos, start=1):
        pagador = _limpiar_nombre(gasto.pagado_por, f"gasto #{idx} (pagado_por)")
        concepto = gasto.concepto.strip() if gasto.concepto and gasto.concepto.strip() else f"Gasto #{idx}"
        monto_centavos = _a_centavos(gasto.monto)

        if gasto.participantes is not None:
            candidatos = _deduplicar_ordenado(
                gasto.participantes, f"gasto #{idx} (participantes)"
            )
            if not candidatos:
                raise ExpenseValidationError(
                    f"El gasto #{idx} ('{concepto}') tiene una lista de participantes vacía."
                )
        else:
            candidatos = list(grupo)

        conjunto_excluir = set(
            _deduplicar_ordenado(
                gasto.excluir, f"gasto #{idx} (excluir)", permitir_duplicados=True
            )
        )
        activos = [persona for persona in candidatos if persona not in conjunto_excluir]
        if not activos:
            raise ExpenseValidationError(
                f"El gasto #{idx} ('{concepto}') excluye a todos los participantes; debe quedar al menos 1."
            )

        conjunto_activos = set(activos)
        excluidos = [persona for persona in grupo if persona not in conjunto_activos]

        num_activos = len(activos)
        base_centavos = monto_centavos // num_activos
        residuo_centavos = monto_centavos % num_activos

        if residuo_centavos > 0:
            absorbido_por = pagador if pagador in conjunto_activos else activos[0]
        else:
            absorbido_por = None

        cuotas_gasto: dict[str, Decimal] = {}
        suma_cuotas = 0
        for persona in activos:
            cuota_persona = base_centavos + (residuo_centavos if persona == absorbido_por else 0)
            corresponde_centavos[persona] += cuota_persona
            cuotas_gasto[persona] = _de_centavos(cuota_persona)
            suma_cuotas += cuota_persona

        if suma_cuotas != monto_centavos:
            raise AssertionError("Invariante violada: la suma de cuotas no coincide con el gasto.")

        pagado_centavos[pagador] += monto_centavos
        total_gastos_centavos += monto_centavos

        desglose.append(
            ExpenseBreakdown(
                indice=idx,
                concepto=concepto,
                pagado_por=pagador,
                monto=_de_centavos(monto_centavos),
                participantes_activos=tuple(activos),
                excluidos=tuple(excluidos),
                cuotas=cuotas_gasto,
                centavos_residuales=_de_centavos(residuo_centavos),
                absorbido_por=absorbido_por,
            )
        )

    saldos_centavos = {
        persona: pagado_centavos[persona] - corresponde_centavos[persona]
        for persona in grupo
    }

    cuadra = (
        sum(pagado_centavos.values()) == total_gastos_centavos
        and sum(corresponde_centavos.values()) == total_gastos_centavos
        and sum(saldos_centavos.values()) == 0
    )

    resumen = tuple(
        PersonSummary(
            nombre=persona,
            pagado=_de_centavos(pagado_centavos[persona]),
            le_corresponde=_de_centavos(corresponde_centavos[persona]),
            saldo_neto=_de_centavos(saldos_centavos[persona]),
        )
        for persona in grupo
    )

    transferencias = _calcular_transferencias(grupo, saldos_centavos)

    return SettlementResult(
        moneda=MONEDA_MXN,
        participantes=tuple(grupo),
        total_gastos=_de_centavos(total_gastos_centavos),
        cuadra=cuadra,
        desglose_gastos=tuple(desglose),
        resumen_personas=resumen,
        transferencias=transferencias,
    )
