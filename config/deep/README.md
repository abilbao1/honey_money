# DEEP — fundamentos (BORRADOR 0.1.0, no congelado)

Autorizado por `DEC-20261030-040` **solo para fundamentos**: contratos y validadores. No hay análisis de empresas,
motor de valoración, adquisición de datos ni cambios en FAST, Stage 1 o Distress. Ningún schema de este
directorio es definitivo: todos llevan `schema_version = 0.1.0-DRAFT`.

## Qué hay

| Módulo (`src/deep/`) | Responsabilidad |
|---|---|
| `hashing.py` | JSON canónico y SHA-256 (sin NaN) |
| `cutoffs.py` | Cuatro fechas explícitas y convención de frontera point-in-time |
| `identity.py` | CIK como clave del emisor; ticker como atributo; multiclase fail-closed |
| `envelope.py` | Artefactos sellados por contenido, padres, `supersedes`, linaje que no puede ampliar cutoffs |
| `sources.py` | `SourceDocument`, `SourcePack`, evaluación point-in-time, verificación de archivos por hash |
| `evidence.py` | `EvidenceLedger`, tipos epistémicos, validadores mecánicos, cobertura de búsqueda contraria |
| `registry.py` + `intake_registry.json` | Limitaciones conocidas y etiquetas de elegibilidad **como datos** |
| `intake.py` | Paquete DEEP-0, graduación de componentes FAST, elegibilidad, sellado fail-closed |
| `fast_reader.py` + `fast_run_registry.json` | **Lector pasivo** de salidas persistidas de FAST y construcción de DEEP-0 (ver abajo) |
| `examples.py` | Ejemplos **sintéticos** deterministas (CIK reservados `99999xxxxx`) |

## Reglas que el código impone

- **Point-in-time:** un documento está disponible en el cutoff `D` solo si su instante autoritativo es `<= D 23:59:59 UTC`
  (convención conservadora, pendiente de aprobación). La fecha de recuperación no importa si la disponibilidad está probada.
  Una fuente posterior al cutoff bloquea el pack; sin prueba (`NONE`) no puede sostener una afirmación material.
- **Evidencia:** un `FACT` solo puede apoyarse en SEC XBRL/filing, regulador o dato de mercado; lo que dice la empresa es
  `MANAGEMENT_STATEMENT`; un TAM nunca es `FACT`; los cálculos se recalculan; no hay dependencias circulares.
- **Declaraciones de la propia empresa (DEC-20261101-042):** las declaraciones verificables del emisor son **evidencia
  atribuida** admisible, también para competencia y moat, pero **nunca confirmación independiente**. El ledger lo informa
  (`corroboration_status`: `INDEPENDENT` / `ATTRIBUTED_ONLY` / `UNSOURCED`; aviso `C-COMPETITIVE-ISSUER-ONLY`). Lo que
  sigue bloqueado es hacerla pasar por confirmación: `corroborated_by` solo admite regulador, tercero independiente u otro
  emisor (`C-CORROBORATION-NOT-INDEPENDENT`; el sell-side y el consenso no cuentan). Una cadena sin ninguna fuente
  (`C-COMPETITIVE-NO-SOURCE`) también bloquea. La definición de independencia (DEC-041 §2) no cambia.
- **Antítesis (DEC-20261101-042):** cada elemento central necesita una búsqueda registrada de evidencia contraria que sea
  **independiente**: no puede repetir la consulta de apoyo (`E-CONTRA-SEARCH-NOT-INDEPENDENT`) y, si declara las fuentes
  consultadas, avisa cuando son solo documentos del propio emisor (`E-CONTRA-SEARCH-ISSUER-ONLY`). **No existe un mínimo de
  claims nuevos**: `NOT_FOUND` de una búsqueda documentada es un resultado válido; exigir hallazgos haría producir claims
  para satisfacer al validador en lugar de buscar.
- **Ausente no es cero:** `MetricValue` solo admite `0.0` como `REPORTED_ZERO`; un TTM no puede venir de un fallback anual.
- **Distress:** `deep_coverage_assessed` es `PARTIAL` por defecto y `COMPLETE` está prohibido mientras `FAST-INC-03` esté
  abierta. `NO_BLOCKING_EVIDENCE_FOUND` nunca equivale a ausencia de distress.
- **Elegibilidad no es autorización:** `may_start_research` exige una referencia a una decisión humana.
- **Autoridad de política:** DEEP no incrusta hashes de política ni de runtime. El llamador aporta la evidencia desde el
  registro de gobernanza; un origen `CANONICAL` sin ella no se puede sellar.
- **Sintético:** `synthetic=true` ⇔ CIK `99999xxxxx`; un paquete sintético no puede ser `CANONICAL`.

## Lector pasivo de FAST (`fast_reader.py`)

Lee los archivos de **un** directorio de run, en solo lectura, y construye el `FastLayer` de DEEP-0 por **CIK**. No importa
ni invoca código de FAST/Stage 1, no recalcula puntuaciones, coberturas ni gates, no repara ni rellena campos y no escribe.
Lo único que computa son SHA-256 de archivos y del payload de política (una comparación, no un recálculo de FAST).

- **Política:** `load_policy_authority` lee el manifiesto de gobernanza (estado `RATIFIED_PRODUCTION_POLICY`), vuelve a
  hashear el archivo de política (el hash de 2.1.1 es el SHA-256 canónico del **archivo completo**) y exige que el run use
  exactamente esa versión, ese hash de payload y ese runtime bundle. Un run de otra política se rechaza.
- **Identidad y procedencia:** `run_id` = nombre del directorio = `run_id` de cada registro; mismo `data_cutoff` en
  manifiesto y registros; los hashes declarados por el manifiesto coinciden con los archivos; JSON y parquet coinciden celda
  a celda; una fila por CIK.
- **Población:** los estados se asignan a cubos con un mapa **de datos** (`fast_run_registry.json`); un estado desconocido
  se rechaza (`R-STATUS-UNMAPPED`). Los recuentos y las listas de CIK de la reconciliación deben coincidir con los registros.
- **Gates y nulos:** una entidad no puntuada no puede traer puntuación; una puntuada necesita puntuación en [0, 100] y
  cobertura en [0, 1]; `SCORED` con un gate bloqueante es contradicción.
- **Clases de run:** `LEGACY` (solo manifiesto de ejecución pre-H3) → `LEGACY_INTAKE_TEST`, es decir, solo
  `COMPATIBILITY_TEST_ONLY`; `DIAGNOSTIC` (manifiesto de aislamiento que lo declara); `CANONICAL` solo mediante una entrada
  del registro que cite una decisión de gobernanza (un manifiesto no se autopromociona); `UNKNOWN` bloquea. Estructura y
  registro deben coincidir.
- **Etiqueta de cutoff:** si `data_cutoff` es posterior a los cutoffs de fixture/preliminar que declara el propio run, es un
  aviso en `LEGACY` y un bloqueo en runs actuales: la etiqueta no prueba vigencia de los datos.
- **Distress:** se copia lo que FAST reporta, pero `deep_coverage_assessed` queda `PARTIAL` (`FAST-INC-03`).

Cobertura de formatos: el formato `LEGACY` se prueba contra un run real persistido. El formato **actual** (manifiesto de
aislamiento, `fast_input.parquet`, reconciliación de seis cubos) está implementado desde los contratos H3C/H3D/H4C y probado
solo con fixtures sintéticos, porque aún no existe un run actual real. El primero que exista debe leerse con este módulo y
cualquier divergencia se trata como defecto del lector, no se rodea.

## Limitaciones explícitas del intake

| ID | Estado | Efecto |
|---|---|---|
| `FAST-INC-01` | OPEN, obligatoria, bloquea la primera vertical | `accounting_and_disclosure_integrity` se gradúa `NON_EVIDENTIAL` |
| `FAST-INC-03` | OPEN, obligatoria, bloquea la primera vertical | distress `COMPLETE` de FAST no se acepta como evidencia documental |
| `FAST-INC-02` | RESERVED_FOR_ARGON | informativa |
| `FAST-INC-04b` | RESERVED_FOR_ARGON | informativa |
| `FAST-OBS-07` | OBSERVATION | el hash de runtime es una etiqueta, no una atestación |

Cuando Argon resuelva una incidencia se publica una **nueva versión del registro** con `status: RESOLVED` y
`resolution_ref`; el código no cambia. `vertical_ready` solo es `true` cuando no queda ninguna limitación abierta que
bloquee la primera vertical.

## Privacidad y publicación

- Fuentes descargadas, tesis y datos de trabajo van en `data/deep/` (ignorado por Git). El repositorio solo contiene código,
  contratos, registro y ejemplos sintéticos.
- Ningún dato de portfolio, credencial ni ruta personal. Hay tests que lo vigilan.
- Regenerar ejemplos: `write_examples(Path("config/deep/examples"), load_registry())`; un test falla si derivan.

## Decisiones de Dirección (DEC-20261030-041, DEC-20261101-042) y pendientes

Los contratos siguen siendo **borradores** hasta completar una primera vertical: no se congelan schemas, vocabularios ni
jerarquías (DEC-20261101-042).

**Decididas** (convención de frontera, independencia, licencias e integración):

1. Frontera point-in-time: instante autoritativo `<= corte 23:59:59 UTC`.
2. Independencia para competencia y moat: regulador, tercero independiente u otro emisor; el sell-side y el consenso no cuentan.
3. `deep/foundations` se integra en `main` por fast-forward (el push lo hace Dirección).
4. Fuentes de la v1: solo exhibits públicos de 8-K de la SEC; las transcripciones son un hueco declarado hasta autorizar una fuente con licencia.
5. (042) Declaraciones del emisor = evidencia atribuida, no confirmación independiente; antítesis = búsqueda independiente documentada, sin mínimo de claims; lector pasivo de FAST autorizado.

**Pendientes:**

1. Vocabulario final de tipos epistémicos y jerarquía de fuentes (propuesta: los 9 tipos y 6 niveles actuales, sin pesos numéricos).
2. Conjunto obligatorio de evidencia documental de distress por perfil (`FAST-INC-03`, lo define Argon).
3. Resolución de `FAST-INC-01` y `FAST-INC-03` por Argon antes de la primera vertical.
4. Congelación de schemas (hoy todos son BORRADOR 0.1.0).

## Diseño de etapas (solo documentos)

`docs/deep/etapas_dossier_tesis_antitesis_sintesis_seguimiento_BORRADOR.md` describe el dossier, la tesis, la antítesis, la
síntesis y el contrato de seguimiento. No hay código de esas etapas.
