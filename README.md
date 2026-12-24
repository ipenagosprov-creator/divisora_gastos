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

Formato de `--cobro` / `-c` (**obligatorio para cada participante**):
- `Persona:efectivo`
- `Persona:transferencia:Banco:CLABE18`
- `Persona:ambos:Banco:CLABE18`

```bash
uv run divisora-gastos \
  -p "Ana,Luis,Carlos,Sofía" \
  -c "Ana:ambos:BBVA:012180001234567890" \
  -c "Luis:transferencia:Banorte:072180009876543210" \
  -c "Carlos:efectivo" \
  -c "Sofía:transferencia:Santander:014180005555666677" \
  -g "Ana:600:Cena de tacos" \
  -g "Luis:100:Uber al aeropuerto:sin=Sofía" \
  -g "Carlos:250:Café y pan dulce:entre=Ana,Carlos"
```

Si omites `-p` / `--participantes`, la lista de integrantes se infiere automáticamente en orden de aparición en los gastos (y igualmente debes registrar `-c` para cada integrante).

### 3. Salida estructurada JSON (`--json`)

Agrega `--json` a cualquier comando para obtener una respuesta JSON determinista lista para validación automática:

```bash
uv run divisora-gastos -f examples/viaje_amigos.json --json
```

## Formato del archivo JSON de entrada

Todo participante debe tener registrada su preferencia de cobro en el campo raíz `"metodos_pago"` (`"efectivo"`, `"transferencia"` o `"ambos"`). Cuando el método es `"transferencia"` o `"ambos"`, se exige `"banco"` y una `"cuenta"` CLABE interbancaria como cadena de exactamente 18 dígitos numéricos:

```json
{
  "moneda": "MXN",
  "participantes": ["Ana", "Luis", "Carlos", "Sofía"],
  "metodos_pago": {
    "Ana": {
      "metodo": "ambos",
      "banco": "BBVA",
      "cuenta": "012180001234567890"
    },
    "Luis": {
      "metodo": "transferencia",
      "banco": "Banorte",
      "cuenta": "072180009876543210"
    },
    "Carlos": {
      "metodo": "efectivo"
    },
    "Sofía": {
      "metodo": "transferencia",
      "banco": "Santander",
      "cuenta": "014180005555666677"
    }
  },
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

## Reglas de cálculo y validación

1. **Precisión exacta en centavos (`Decimal("0.01")`)**: nunca se utiliza aritmética `float` para dividir montos.
2. **Centavos residuales**: cuando un gasto no se divide de forma exacta entre `k` participantes activos (`residuo = total_centavos % k`), los centavos sobrantes los absorbe **quien pagó el gasto** (si participa en él); si quien pagó está excluido de ese gasto, los absorbe el primer participante activo listado.
3. **Preferencia de cobro y cuenta CLABE**: cada participante debe definir su método (`efectivo`, `transferencia` o `ambos`). Para `transferencia` y `ambos` se exige nombre del banco y cuenta CLABE de 18 dígitos numéricos (`str`); para `efectivo` no se admiten banco ni cuenta. Las transferencias sugeridas informan el método, banco y CLABE del destinatario.
4. **Cuadre garantizado**: en cada ejecución se verifica que `suma(pagado) == suma(le_corresponde) == total_gastos` y que la suma de saldos netos sea exactamente `$0.00 MXN` (`"cuadra": true`).
5. **Códigos de salida CLI**:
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
