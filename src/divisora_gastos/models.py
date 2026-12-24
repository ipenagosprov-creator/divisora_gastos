from dataclasses import dataclass
from decimal import Decimal

METODOS_PAGO_VALIDOS = ("efectivo", "transferencia", "ambos")


class ExpenseValidationError(ValueError):
    pass


@dataclass(frozen=True)
class PaymentInfo:
    metodo: str
    banco: str | None = None
    cuenta: str | None = None


@dataclass(frozen=True)
class Expense:
    pagado_por: str
    monto: Decimal
    concepto: str = ""
    participantes: tuple[str, ...] | None = None
    excluir: tuple[str, ...] = ()


@dataclass(frozen=True)
class ExpenseBreakdown:
    indice: int
    concepto: str
    pagado_por: str
    monto: Decimal
    participantes_activos: tuple[str, ...]
    excluidos: tuple[str, ...]
    cuotas: dict[str, Decimal]
    centavos_residuales: Decimal
    absorbido_por: str | None


@dataclass(frozen=True)
class PersonSummary:
    nombre: str
    pagado: Decimal
    le_corresponde: Decimal
    saldo_neto: Decimal
    metodo_pago: str
    banco: str | None = None
    cuenta: str | None = None

    @property
    def estado(self) -> str:
        if self.saldo_neto > Decimal("0.00"):
            return "recibe"
        if self.saldo_neto < Decimal("0.00"):
            return "debe_pagar"
        return "saldado"


@dataclass(frozen=True)
class Transfer:
    de: str
    para: str
    monto: Decimal
    metodo_pago: str
    banco: str | None = None
    cuenta: str | None = None


@dataclass(frozen=True)
class SettlementResult:
    moneda: str
    participantes: tuple[str, ...]
    metodos_pago: dict[str, PaymentInfo]
    total_gastos: Decimal
    cuadra: bool
    desglose_gastos: tuple[ExpenseBreakdown, ...]
    resumen_personas: tuple[PersonSummary, ...]
    transferencias: tuple[Transfer, ...]
