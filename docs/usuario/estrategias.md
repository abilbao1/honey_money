[← 1. El recorrido de una empresa](recorrido.md) · [Índice](guia.md) · [Siguiente: 3. Con IA o en modo mecánico →](ia-y-modo-mecanico.md)

# 2. Las tres estrategias en lenguaje llano

Honey Money trabaja con tres estrategias complementarias sobre empresas estadounidenses. Todas excluyen bancos, aseguradoras, inmobiliarias cotizadas (REIT), vehículos sin negocio operativo (SPAC, fondos), emisores extranjeros y sectores cuya contabilidad o riesgo exige modelos propios (materias primas y biotecnología clínica en pérdidas).

---

## Comparativa rápida

| | Value Investing | Compounders | Small Caps |
|---|---|---|---|
| **Tamaño de empresa** | `≥ 3.600 M$` | `≥ 3.600 M$` | `50 M$ – 4.400 M$` (incluye *micro caps*) |
| **Qué busca** | Negocios consolidados de calidad comprados baratos frente a su caja actual. | Negocios medianos o grandes capaces de reinvertir a alto retorno y crecer muchos años. | Empresas pequeñas con potencial de multiplicarse en 2–4 años y buena asimetría alcista/bajista. |
| **Peligro principal** | **Trampa de valor:** parece barata por su pasado, pero el negocio se deteriora. | **El motor que se gasta:** se acaba la pista, cae el retorno de lo reinvertido o ya está todo pagado. | **Crecimiento frágil:** pico puntual, dilución, falta de caja o economía unitaria que no escala. |
| **Tasa exigida en DEEP** | **9 %** anual | **10 %** anual | **11 %** anual |
| **Puerta FAST → DEEP** | Auto `≥ 90` · Manual `80–90` (calidad `≥ 70`) | Auto `≥ 85` · Manual `75–85` (calidad `≥ 60`) | Auto `≥ 85` · Manual `75–85` (calidad `≥ 55`) |
| **Peso calidad / precio** | 65 % calidad / 35 % precio | 85 % calidad / 15 % precio | 75 % calidad / 25 % precio |
| **Salida por deterioro** | Nota combinada FAST `< 75` o fallo de mandato | Calidad FAST `< 60` o fallo de mandato | Calidad FAST `< 55` o fallo de mandato |
| **Salida por sobreextensión** | Integrada en combinada `< 75` | `vProf < 35` + salida técnica en 2 escalones (base `50 % / 50 %`) | `vProf < 50` + salida técnica en 2 escalones (base `60 % / 40 %`) |

*Todas las cifras anteriores proceden de la configuración vigente de cada estrategia (`Value Investing 2.2.0 / DEEP 1.5.0`, `Compounders 4.2.0 / DEEP 2.2.0`, `Small Caps 4.4.0 / DEEP 2.2.0`). El límite superior de cada banda manual marca el inicio de la automática, y hay un tope de seguridad de **10** candidatas automáticas por estrategia.*

---

## 1. Value Investing

- **Qué busca:** empresas maduras, rentables y con caja recurrente que cotizan con descuento frente a un valor prudente sin exigir grandes crecimientos.
- **Qué exige para pasar el filtro:** beneficio operativo positivo, **caja de mantenimiento tras descontar la remuneración en acciones (SBC)** positiva hoy y en al menos el 80 % de los últimos 5 años, y no estar encogiendo de forma sostenida (ni caer más de un 5 % en ventas el último año).
- **Qué mira la nota de calidad:** rentabilidad sostenida del capital y márgenes (**32 %**), estabilidad y balance (**28 %**), trato al accionista —dividendos, recompras y baja dilución— (**20 %**), crecimiento por acción y tendencia del margen bruto (**12 %**) y conversión de beneficios en caja (**8 %**). Penaliza aparte los problemas contables, apalancamiento extremo, dilución, reparto pagado con deuda o infrainversión crónica.
- **Cómo valora el precio:** compara el valor de la empresa frente a tres medidas limpias —que descuentan siempre la remuneración en acciones y reconocen el 50 % de la I+D como inversión—: el valor sin crecimiento al 9 %, el beneficio operativo normalizado de 5 años y la caja económica.
- **En DEEP (tasa 9 %):** pone el foco en el margen de seguridad frente al valor sin crecimiento, el poder de subir precios, la concentración en un solo producto/marca, si el crecimiento viene de unidades o solo de precios y si existe un catalizador interno.
- **Cuándo propone revisar salida:** cuando la nota combinada cae por debajo de **75** (lo que captura a la vez un deterioro del negocio o un encarecimiento excesivo) o si se activan las reglas de invalidación de la tesis.

---

## 2. Compounders (medianas y grandes en crecimiento)

- **Qué busca:** negocios de gran calidad que aumentan sus ventas y su caja por acción durante muchos años reinvirtiendo sus beneficios con retornos altos, sin depender de compras caras ni de endeudarse.
- **Qué exige para pasar el filtro:** crecimiento de ventas por acción de al menos el **8 % anual** a 3 años. No exige ser ya muy rentable ni autofinanciarse desde el primer día si la reinversión tiene sentido, pero la calidad y el balance pesan mucho en la nota.
- **Qué mira la nota de calidad (4 pilares iguales al 25 %):**
  1. *Rentabilidad del capital:* ROIC, retorno de lo reinvertido en los últimos 3 años (ROIIC) y margen de caja de mantenimiento.
  2. *Ventaja competitiva:* nivel y estabilidad del margen bruto, beneficio bruto sobre activos y margen operativo.
  3. *Calidad del crecimiento:* ventas por acción, baja volatilidad, poca dependencia de adquisiciones y poco fondo de comercio.
  4. *Balance:* deuda neta frente al beneficio operativo.
- **Cómo valora el precio:** combina en un 60 % la caja normal del accionista frente al valor de la empresa y en un 40 % una rentabilidad implícita mecánica que tiene en cuenta el crecimiento (con tope prudente).
- **En DEEP (tasa 10 %):** se centra en comprobar si el motor sigue teniendo pista, si cada dólar reinvertido rinde por encima del 10 %, si el crecimiento es orgánico y si el precio ya descuenta un ritmo que casi ninguna empresa comparable ha logrado sostener.
- **Cuándo propone revisar salida:** separa los dos motivos para no expulsar demasiado pronto a una ganadora que sube de precio:
  - *Por deterioro:* si pierde el mandato de crecimiento, baja de **60** de calidad o se rompen las reglas de su tesis.
  - *Por sobreextensión:* si su valoración entre empresas rentables cae a **`vProf < 35`** (muy cara frente al universo rentable), se activa un aviso que te propone ejecutar **Análisis técnico** y fija **dos escalones de salida** adaptados a la volatilidad (reparto base `50 % / 50 %`; señal definitiva: pérdida de la media semanal respetada durante la tendencia alcista, con referencia de estrategia en la media de 50 semanas).

---

## 3. Small Caps (asimetría en pequeñas y *micro caps*)

- **Qué busca:** empresas pequeñas (`50 M$` a `4.400 M$`) que crecen rápido con buena economía unitaria y pueden multiplicar su valor en 2–4 años, aceptando incluso compañías cerca del punto de equilibrio (prerrentables con fuerte inversión en I+D) si tienen colchón financiero y disciplina.
- **Qué exige para pasar el filtro:** ingresos mínimos de `5 M$`, crecimiento interanual `≥ 12 %` (sin picos puntuales extremos por encima de `2,5×` su ritmo a 3 años), dilución `≤ 6 %`, estar cerca del equilibrio operativo (`≥ −20 %` de margen operativo o `≥ −15 %` de margen de caja de mantenimiento) y solvencia (deuda moderada si ya gana dinero, o caja neta / al menos **18 meses de pista de caja** si aún quema efectivo). Excluye además farmacéuticas/biotecnológicas en pérdidas o con ingresos erráticos por pagos puntuales.
- **Qué mira la nota de calidad:** calidad del crecimiento (**28 %**), cercanía al punto de inflexión reconociendo el 100 % de la I+D (**22 %**), economía unitaria e innovación (**25 %**) y disciplina financiera / baja dilución (**25 %**).
- **Veto de entrada automático:** el estudio histórico demostró que tres señales rojas son especialmente destructivas en empresas pequeñas: **crecimiento comprado** (adquisiciones `> 35 %` de ventas en 3 años), **margen bruto cayendo** (`< −3` puntos frente a 3 años) y **frenazo estructural**. Si aparece cualquiera de las tres en rojo, FAST descarta directamente la candidata antes de DEEP y bloquea su entrada.
- **En DEEP (tasa 11 %):** da protagonismo conjunto a la rentabilidad esperada y a la **asimetría** (cuánto se gana en el escenario alcista frente a cuánto se puede perder en un bajista realista de −35 % a −65 %). En empresas todavía sin caja positiva, calcula el **margen del año 5 que exige el precio actual** y lo contrasta con su margen antes de I+D.
- **Cuándo propone revisar salida:**
  - *Por deterioro:* si pierde el mandato, cae por debajo de **55** de calidad o rompe sus reglas de tesis.
  - *Por sobreextensión:* cuando la valoración entre rentables cae a **`vProf < 50`**, la app propone ejecutar **Análisis técnico** y fija **dos escalones de salida** (reparto base `60 % / 40 %`, ajustado por la volatilidad de la acción; señal definitiva: pérdida de la media semanal respetada durante la tendencia alcista, con referencia de estrategia en la media de 40 semanas).

> **Cómo funcionan los 2 escalones de salida por sobreextensión:** mientras el negocio siga sano pero el precio sea muy exigente (`vProf < 35` en Compounders o `< 50` en Small Caps), la aplicación no propone vender de golpe por estar cara. En su lugar, te recuerda calcular **Análisis técnico** y plantea dos pasos: un **escalón 1** de reducción parcial si se pierde una señal técnica temprana (media rápida o soporte estructural cercano) y un **escalón 2** de salida definitiva si la acción pierde la referencia semanal que había respetado durante toda la tendencia alcista. El reparto entre ambos escalones parte del perfil de cada estrategia (`50 % / 50 %` en Compounders, `60 % / 40 %` en Small Caps) y se ajusta según la volatilidad de la acción.

---

## Por qué las puertas son distintas: qué demostró el estudio histórico

Las diferencias entre los umbrales de las tres estrategias no son arbitrarias: salen de la **simulación histórica semanal 2012–2026** (14,9 años, con comisiones y deslizamiento realistas, liquidez en letras del Tesoro `BIL` y control explícito de empresas desaparecidas).

En la simulación, exigir una nota de `90` en las tres estrategias dejaba las carteras de *Compounders* y *Small Caps* casi vacías la mayor parte del tiempo:

| Estrategia | Posiciones medias a `90 / 85 / 80` | Tiempo medio en liquidez a `90 / 85 / 80` | Umbral validado en el estudio | Rentabilidad anual histórica (A1 en `BIL`) |
|---|---:|---:|---:|---:|
| **Value Investing** | `5,1 / 9,7 / 10,0` | `39 % / 4 % / 5 %` | **`≥ 85`** | **17,0 %** (caída máx. `−27,8 %`) |
| **Compounders** | `0,6 / 3,5 / 7,8` | `90 % / 59 % / 21 %` | **`≥ 80`** | **17,1 %** (caída máx. `−22,4 %`) |
| **Small Caps** | `0,3 / 1,1 / 5,6` | `96 % / 87 % / 41 %` | **`≥ 80`** | **16,5 %** (caída máx. `−42,0 %`) |

*Fuente: simulación histórica `v1.2.0` (`2012-01-06` a `2026-11-20`, escalón FAST + filtro DEEP de entrada).*

De ahí nacen las puertas de la app:
1. **El estudio validó `85` en Value y `80` en Compounders y Small Caps** como punto donde las carteras se llenan de forma equilibrada. Combinando las tres estrategias bajo esas reglas, la cartera histórica obtuvo **18,3 % anual** con pesos fijos `40/40/20` (**18,4 %** con bandas Macro, caída máxima `−23,1 %`, batiendo al S&P 500 en el **98,6–98,8 %** de ventanas móviles de 5 años) frente al **13,9 %** del S&P 500 (`−31,8 %` de caída máxima).
2. **En la app, la puerta automática se fija 5 puntos por encima** (`90` en Value, `85` en Compounders y Small Caps) para que no se lancen análisis DEEP masivos en bloque cada semana.
3. **Toda la franja validada por el estudio queda abierta en la zona manual** (`80–90` en Value, `75–85` en Compounders y Small Caps), de modo que tú eliges bajo demanda qué empresas estudiar con DEEP.

*Recuerda que una simulación histórica sirve para comprobar coherencia y calibrar reglas, no garantiza resultados futuros. En la pantalla **Registro del motor** puedes seguir los resultados reales hacia adelante desde la puesta en marcha.*

---

[← 1. El recorrido de una empresa](recorrido.md) · [Índice](guia.md) · [Siguiente: 3. Con IA o en modo mecánico →](ia-y-modo-mecanico.md)
