# DEEP — diseño de etapas: dossier, tesis, antítesis, síntesis y seguimiento (BORRADOR)

Estado: **diseño en papel, sin código**. Amparado por `DEC-20261101-042`. Nada aquí está congelado; los contratos
se materializarán como borradores `0.1.0-DRAFT` cuando Dirección lo autorice y se revisarán tras la primera vertical.
Fuera de alcance: valoración, adquisición con red, análisis de empresas reales. `FAST-INC-01` y `FAST-INC-03`
(reservadas para Argon) bloquean la primera vertical completa.

## 1. Cadena de artefactos

Cada etapa es un artefacto **sellado** (hash de contenido) cuyos padres son los hashes de la etapa anterior. Un hijo no
puede ampliar ningún cutoff de sus padres. Una etapa nueva nunca reescribe a la anterior: la sustituye (`supersedes`).

| # | Artefacto | Entradas (hashes padres) | Produce | Existe hoy |
|---|---|---|---|---|
| 0 | `DeepIntakePackage` (DEEP-0) | salidas FAST leídas por `fast_reader` | identidad, capa FAST tal como se reportó, limitaciones, elegibilidad | sí |
| 1 | `SourcePack` | DEEP-0 | fuentes con hash, licencia y prueba point-in-time | sí |
| 2 | `EvidenceLedger` | SourcePack | claims tipados, cálculos, registro de búsquedas | sí |
| 3 | **Dossier** | ledger | el negocio descrito solo con claims; mapa de elementos; registro de huecos | diseño |
| 4 | **Tesis** | dossier | proposición falsable por elementos, supuestos y criterios de refutación | diseño |
| 5 | **Antítesis** | dossier + tesis (solo su estructura) | búsqueda contraria documentada, hipótesis rivales, modos de fallo | diseño |
| 6 | **Síntesis** | tesis + antítesis | estado final por elemento, contradicciones abiertas, tesis revisada o *no hay tesis* | diseño |
| — | Escenarios / valoración / riesgo | síntesis | **no autorizado todavía** | — |
| 7 | **Contrato de seguimiento** | síntesis | qué se vigila, con qué umbral y cuándo se revisa | diseño |
| 8 | Revisión humana | todo lo anterior | `HUMAN_DECISION` registradas | parcial (tipo epistémico) |

FAST entra solo como **enrutamiento y contexto**: su puntuación jamás es evidencia de la tesis. Los componentes graduados
`NON_EVIDENTIAL`, `DIAGNOSTIC_ONLY` o `NOT_SCORED` no se citan como hechos.

## 2. Reglas transversales

1. **Todo número del texto sale de un claim del ledger.** La prosa referencia `CLM-*`; un número sin claim es un error
   (comprobación de números huérfanos, pendiente de construir).
2. **Atribuido no es confirmado.** Lo que dice el emisor es evidencia atribuida (admisible); la confirmación independiente
   exige regulador, tercero independiente u otro emisor. Cada elemento lleva su estado (`INDEPENDENT` / `ATTRIBUTED_ONLY` /
   `UNSOURCED`, ya calculado por `corroboration_status`) y **ninguna etapa posterior puede subirlo**.
3. **Ausente no es cero ni neutro.** Un dato que falta queda como hueco declarado, no como valor por defecto.
4. **Tipos epistémicos** (los 9 actuales, sin pesos numéricos): la tesis y la síntesis solo producen `INFERENCE`,
   `ASSUMPTION`, `FORECAST` o `SCENARIO` con `basis_claim_ids`; los hechos solo entran por el ledger.
5. **Point-in-time:** un seguimiento posterior abre un ledger nuevo con cutoffs nuevos; no corrige el original.
6. **`research_actionable = false`** en todo artefacto de esta cadena. Las condiciones de compra/revisión/venta son
   *condiciones de investigación*, no órdenes.
7. **Fallo cerrado:** cada etapa tiene validadores mecánicos y se sella solo si no hay bloqueos. El juicio (calidad del
   razonamiento) no se automatiza; se somete a revisión humana.

## 3. Dossier

**Propósito:** describir el negocio con trazabilidad completa, antes de formular ninguna tesis.

**Contenido** (cada afirmación es un `CLM-*`): modelo de negocio y segmentos; economía unitaria y fuentes de ingreso;
competencia y barreras; calidad de la gestión y asignación de capital; estructura de capital y obligaciones; riesgos
declarados; serie financiera histórica (de filings, no de FAST).

**Estructura:** lista de **elementos** (`EL-*`) que la tesis necesitará (p. ej. crecimiento, ventaja competitiva, demanda,
calidad de beneficios), cada uno con sus claims de apoyo, y un **registro de huecos** (`GAP-*`): qué no se pudo
verificar, por qué (fuente no autorizada, sin prueba point-in-time, sin licencia) y qué impacto tiene.

**Validadores propuestos:** cobertura de elementos (`check_element_coverage` ya existe); todo hueco con motivo; ningún claim
`CORE` sobre fuente con PIT `UNKNOWN`/`UNPROVEN`; transcripciones declaradas como hueco mientras no haya fuente con licencia
(DEC-041 §4); sin TAM como `FACT`.

**Puerta humana:** aprobar que el dossier es suficiente o aceptar explícitamente los huecos.

## 4. Tesis

**Propósito:** una proposición **falsable** sobre por qué el negocio podría crear valor, descompuesta en elementos.

**Estructura por elemento:**
- enunciado y claims de apoyo (con su estado de confirmación);
- **supuestos** explícitos (`ASSUMPTION` con razonamiento) y lo que debería ser cierto para que el elemento se sostenga;
- **indicador observable**, fuente futura y fecha plausible de la próxima observación;
- **criterio de refutación declarado de antemano** (qué observación la tumbaría).

No fija horizonte universal ni tasa de descuento (decisión de Dirección, pendiente). Una tesis puede declarar `ATTRIBUTED_ONLY`
en un elemento pero no puede llamarlo «confirmado».

**Validadores propuestos:** todo elemento con apoyo, indicador y criterio de refutación; todo criterio observable (tiene fuente
y fecha candidata); los supuestos no se disfrazan de hechos; ningún número sin claim.

## 5. Antítesis

**Propósito:** intentar de verdad que la tesis falle. Se ejecuta como pasada separada que parte del dossier y de la
*estructura* de la tesis (elementos e indicadores), no de su narrativa, para no heredar su encuadre.

**Qué debe demostrar (DEC-042): una búsqueda independiente, no una cuota de hallazgos.**
- por elemento, al menos una búsqueda de contradicción registrada (`SearchLogEntry`) cuya consulta **no repite** la de apoyo,
  con ámbito y, cuando se pueda, las fuentes consultadas; si solo se consultó al propio emisor, queda un aviso;
- resultado `FOUND` (con claims `stance=CONTRADICTS`), `NOT_FOUND` (válido) o `NOT_SEARCHABLE` (hueco declarado; no cuenta como búsqueda);
- **no hay mínimo de claims nuevos.** La calidad se mide por la trazabilidad de la búsqueda, no por el recuento.

**Contenido adicional:** (a) la mejor versión de la posición contraria con claims citados, no retórica; (b) **explicaciones
rivales** de los mismos hechos y qué evidencia las distinguiría; (c) *pre-mortem*: cómo fallaría la tesis y con qué señal
temprana; (d) la evidencia ausente que sería decisiva.

**Anti-manipulación:** consulta espejo → bloqueo (`E-CONTRA-SEARCH-NOT-INDEPENDENT`); búsquedas con instante y fuentes
verificables contra el SourcePack; fuente posterior al cutoff → bloqueo (`E-LOG-SOURCE-AFTER-CUTOFF`).

**Puerta humana:** revisar si las búsquedas fueron razonables (el validador no puede juzgarlo).

## 6. Síntesis

**Propósito:** reconciliar tesis y antítesis sin promediarlas.

**Estado por elemento** (cualitativo, derivado de reglas):

| Estado | Condición mínima |
|---|---|
| `SOSTENIDO_CONFIRMADO` | apoyo con al menos un claim `INDEPENDENT`; sin contradicción abierta |
| `SOSTENIDO_ATRIBUIDO` | apoyo solo `ATTRIBUTED_ONLY`; sin contradicción abierta |
| `DEBILITADO` | contradicción creíble sin refutar, o apoyo con PIT `UNPROVEN` |
| `REFUTADO` | contradicción independiente que cumple el criterio de refutación de la tesis |
| `NO_CONCLUYENTE` | búsqueda `NOT_SEARCHABLE`, huecos centrales o evidencia insuficiente |

**Reglas:** la síntesis no introduce hechos nuevos (solo `INFERENCE`/`ASSUMPTION`/`HUMAN_DECISION` con base); no puede
elevar un estado por encima de lo que permite la evidencia; las contradicciones sin resolver se **listan**, no se compensan;
«convicción» no es un número. Resultado legítimo: **no hay tesis**.

**Salida:** tesis revisada (o su ausencia), contradicciones abiertas, lista de supuestos que una valoración futura tendría
que cuantificar (sin cifras) y huecos que condicionan cualquier conclusión.

## 7. Contrato de seguimiento

**Propósito:** convertir la síntesis en una lista de cosas que observar, con umbrales declarados de antemano.

**Campos (propuestos):** `tracking_id`; `thesis_hash`; por elemento: indicador, tipo de fuente, cadencia, umbral que
confirma, umbral que refuta, disparador de revisión y próxima oportunidad de observación; disparadores por evento (cambio de
auditor, reexpresión, deuda/going concern, cambios de control, ítems relevantes de 8-K); `review_by` (fecha de caducidad de la
tesis); responsable humano; `research_actionable = false`; `human_review_required = true`.

**Condiciones de compra / revisión / venta:** solo como condiciones de investigación (p. ej. «revisar si el indicador X cruza
Y»). Ninguna lleva precio objetivo ni orden. Una observación nueva produce un ledger nuevo y, si procede, una síntesis nueva
que sustituye a la anterior.

**Validadores propuestos:** todo umbral observable y con fuente; todo elemento `SOSTENIDO_*` o `DEBILITADO` con indicador;
`review_by` posterior al cutoff; `research_actionable` siempre `false`.

## 8. Revisión humana

Tres puertas, registradas como `HUMAN_DECISION` (quién, cuándo, qué): (1) dossier suficiente y huecos aceptados;
(2) antítesis razonable; (3) síntesis y contrato de seguimiento aprobados. Sin las tres no hay artefacto final. La elegibilidad
de DEEP-0 no sustituye a ninguna.

## 9. Lo que no se automatiza

Calidad del razonamiento, relevancia de las fuentes elegidas, razonabilidad de las búsquedas y juicio sobre si una
contradicción cumple el criterio de refutación. Los validadores solo impiden las trampas mecánicas (número sin fuente,
confirmación inflada, búsqueda espejo, cutoff ampliado, hueco oculto).

## 10. Preguntas abiertas para Dirección

1. ¿Los cinco estados de síntesis bastan o se necesita un vocabulario distinto? (propuesta: mantenerlos, sin pesos).
2. ¿Quién ejerce la puerta humana de la antítesis y con qué criterio mínimo?
3. ¿Cadencia por defecto del seguimiento (trimestral con cada 10-Q, más disparadores por evento)?
4. ¿Se acepta que `NO_CONCLUYENTE` sea resultado final válido de una vertical?
5. Horizonte y tasa de descuento siguen sin fijar (necesarios solo para la etapa de valoración).

## 11. Orden de construcción (cuando se autorice; no ahora)

1. Contratos pydantic `0.1.0-DRAFT` de Dossier, Tesis, Antítesis, Síntesis y Seguimiento, con ejemplos sintéticos.
2. Validadores mecánicos de la sección 2 y de cada etapa, con controles negativos.
3. Comprobación de números huérfanos en la prosa.
4. Solo después, y con autorización expresa, la primera vertical (requiere `FAST-INC-01` y `FAST-INC-03` resueltas).
