---
name: verificacion
description: Ejecuta las pruebas de divisora_gastos y una corrida de humo de la CLI para confirmar que los cambios no rompen el cálculo ni los códigos de salida. Usar tras cualquier modificación en src/ o tests/.
---

# Verificar

## Verificar el cambio

```bash
python harness.py
```

Desde la raíz usa Python 3.11 o posterior. No requiere `uv`, `pytest` ni red.
El comando descubre la suite y ejecuta la CLI en procesos reales, con casos válidos
e inválidos. Exige salida 0 del harness y `ok: true` en `.harness/report.json`.
Si falla, informa el caso y su traza, corrige la causa y vuelve a ejecutar el comando.
Comparte el resultado y cualquier escenario no cubierto con quien revise el cambio.

## Reglas

- Cálculo siempre con `Decimal`/centavos enteros; nunca `float`.
- Si cambias reglas de cálculo o flags, actualiza `README.md` y `AGENTS.md`.