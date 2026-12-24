# AGENTS.md

## Entorno y comandos principales
- Gestor de paquetes y entorno: `uv` (Python 3.11+, configurado con `.venv` local; sin dependencias externas en tiempo de ejecución).
- Sincronizar entorno: `uv sync`
- Ejecutar verificación sin dependencias (CI / Harness): `python harness.py` (o `uv run python harness.py` si `python` no está en el `PATH` global).
- Ejecutar pruebas con `pytest`: `uv run pytest -v`
- Ejecutar CLI:
  - `uv run divisora-gastos -f examples/viaje_amigos.json`
  - `uv run divisora-gastos -f examples/viaje_amigos.json --json`
  - `uv run python -m divisora_gastos -p "Ana,Luis,Carlos" -c "Ana:ambos:BBVA:012180001234567890" -c "Luis:efectivo" -c "Carlos:efectivo" -g "Ana:100:Tacos"`

## Convenciones de arquitectura y pruebas
- Código fuente en `src/divisora_gastos/`:
  - `models.py`: dataclasses inmutables (`PaymentInfo`, `Expense`, `PersonSummary`, `Transfer`, `SettlementResult`), `METODOS_PAGO_VALIDOS` y `ExpenseValidationError`.
  - `calculator.py`: aritmética exacta en centavos enteros / `Decimal("0.01")` (`MXN`) y validación obligatoria de métodos de cobro por participante (`efectivo`, `transferencia`, `ambos`, con banco y cuenta CLABE estricta de 18 dígitos numéricos cuando aplique). Los centavos residuales (`total_cents % k`) los absorbe `pagado_por` si participa en el gasto, o el primer participante activo listado en caso contrario.
  - `parser.py`: validación estricta de JSON (`parse_float=Decimal`, campo raíz obligatorio `metodos_pago`) y expresiones CLI `-g` y `-c` / `--cobro`.
  - `formatter.py`: salida tabular legible en `MXN` (incluyendo método de pago, banco y CLABE del destinatario en transferencias sugeridas) y serialización determinista `--json`.
  - `cli.py`: códigos de salida deterministas (`0` éxito, `2` error de validación/uso en `stderr`).
