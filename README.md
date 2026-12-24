# divisora_gastos

Calculadora CLI en Python para dividir gastos grupales en **pesos mexicanos (`MXN`)** a partir de un archivo JSON o argumentos de consola. Diseñada sin dependencias externas de ejecución (librería estándar de Python), con aritmética exacta al centavo y salida dual (reporte legible en consola + `--json` determinista para automatización o pruebas con un *Agent Harness*).

## Requisitos e instalación

El proyecto utiliza [`uv`](https://docs.astral.sh/uv/) y Python `>=3.11`:

```bash
uv sync
```

## Uso desde la línea de comandos

### 1. Usando un archivo JSON

```bash
uv run divisora-gastos -f examples/viaje_amigos.json
```

También puedes pasar la ruta como argumento posicional o leer desde `stdin` con `-f -`:

```bash
uv run divisora-gastos examples/viaje_amigos.json
cat examples/viaje_amigos.json | uv run divisora-gastos -f -
```

### 2. Usando argumentos de consola

Formato de `--gasto` / `-g`:
`Pagador:Monto[:Concepto][:sin=Persona1,Persona2 | :entre=Persona1,Persona2]`

```bash
uv run divisora-gastos \
  -p "Ana,Luis,Carlos,Sofía" \
  -g "Ana:600:Cena de tacos" \
  -g "Luis:100:Uber al aeropuerto:sin=Sofía" \
  -g "Carlos:250:Café y pan dulce:entre=Ana,Carlos"
```

Si omites `-p` / `--participantes`, la lista de integrantes se infiere automáticamente en orden de aparición.

### 3. Salida estructurada JSON (`--json`)

Agrega `--json` a cualquier comando para obtener una respuesta JSON determinista lista para validación automática:

```bash
uv run divisora-gastos -f examples/viaje_amigos.json --json
```

## Formato del archivo JSON de entrada

```json
{
  "moneda": "MXN",
  "participantes": ["Ana", "Luis", "Carlos", "Sofía"],
  "gastos": [
    {
      "concepto": "Cena de tacos",
      "pagado_por": "Ana",
      "monto": 600.00
    },
    {
      "concepto": "Uber al aeropuerto",
      "pagado_por": "Luis",
      "monto": 100.00,
      "excluir": ["Sofía"]
    },
    {
      "concepto": "Café y pan dulce",
      "pagado_por": "Carlos",
      "monto": 250.00,
      "participantes": ["Ana", "Carlos"]
    }
  ]
}
```

## Reglas de cálculo y redondeo

1. **Precisión exacta en centavos (`Decimal("0.01")`)**: nunca se utiliza aritmética `float` para dividir montos.
2. **Centavos residuales**: cuando un gasto no se divide de forma exacta entre `k` participantes activos (`residuo = total_centavos % k`), los centavos sobrantes los absorbe **quien pagó el gasto** (si participa en él); si quien pagó está excluido de ese gasto, los absorbe el primer participante activo listado.
3. **Cuadre garantizado**: en cada ejecución se verifica que `suma(pagado) == suma(le_corresponde) == total_gastos` y que la suma de saldos netos sea exactamente `$0.00 MXN` (`"cuadra": true`).
4. **Códigos de salida CLI**:
   - `0`: cálculo exitoso.
   - `2`: error de validación o argumentos inválidos (mensaje descriptivo en `stderr`).

## Pruebas y verificación

Sin dependencias externas (usado en CI / GitHub Actions):

```bash
python harness.py
```

Con `uv` y `pytest`:

```bash
uv run pytest -v
```
