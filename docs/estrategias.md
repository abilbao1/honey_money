# Estrategias en Honey Money

Honey Money incluye tres estrategias complementarias sobre empresas cotizadas en Estados Unidos, gobernadas íntegramente por ficheros de configuración en [`config/`](../config/).

---

## Resumen comparativo

| Estrategia | Fichero FAST | Fichero DEEP | Qué busca | Peso Calidad / Precio | Tasa exigida DEEP |
|---|---|---|---|---|---|
| **Value Investing** | `config/strategies/value_investing.json` | `config/deep_strategies/value_investing.json` | Negocios maduros y rentables con caja de mantenimiento recurrente comprados con descuento. | `65 % / 35 %` | `9 %` |
| **Compounders** | `config/strategies/mid_large.json` | `config/deep_strategies/mid_large.json` | Empresas medianas o grandes capaces de reinvertir caja a alto retorno durante años. | `85 % / 15 %` | `10 %` |
| **Small Caps** | `config/strategies/small_cap.json` | `config/deep_strategies/small_cap.json` | Empresas pequeñas (`50–4.400 M$`) con fuerte crecimiento orgánico y asimetría alcista/bajista. | `75 % / 25 %` | `11 %` |

Para leer la explicación completa en español llano —incluyendo qué exige cada filtro, cómo funcionan las salidas en dos escalones por sobreextensión y por qué las puertas FAST → DEEP vienen calibradas por la simulación histórica 2012–2026—, consulta el capítulo completo:

➡️ **[Leer el capítulo completo: Las tres estrategias en lenguaje llano](usuario/estrategias.md)**

---

## Ajustar parámetros sin tocar Python

Todo parámetro económico (tamaños mínimos, reglas de mandato, pesos de pilares, curvas de puntuación, umbrales de puerta FAST → DEEP, tasas de descuento, señales críticas y criterios de salida) vive en `config/`:

- **Ajustes rápidos de una estrategia existente:** edita su JSON en `config/strategies/<id>.json` (FAST) o `config/deep_strategies/<id>.json` (DEEP) e incrementa el número de versión. Puedes probar una copia aparte sin tocar la original ejecutando:
  ```bash
  honey_money run --strategy ruta/a/mi_copia.json --offline --cutoff AAAA-MM-DD
  ```
- **Regla de caducidad:** subir una versión *major* o *minor* indica a la app que los análisis antiguos pertenecen a una versión previa de la estrategia.

---

## ¿Quieres diseñar una estrategia propia desde cero?

Hemos preparado una guía específica, clara y sin tecnicismos excesivos sobre cómo abordar la creación y validación de una estrategia nueva en Honey Money:

➡️ **[Cómo diseñar y probar una nueva estrategia](crear_estrategia.md)**

Si además quieres ver los estudios técnicos detallados de diseño de cada estrategia incluida en producción:
- [Diseño de Value Investing](strategies/value_investing.md)
- [Diseño de Compounders (`mid_large`)](strategies/mid_large_compounder.md)
- [Diseño de Small Caps (`small_cap`)](strategies/small_cap_asymmetry.md)
