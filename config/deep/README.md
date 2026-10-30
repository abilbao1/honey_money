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
| `examples.py` | Ejemplos **sintéticos** deterministas (CIK reservados `99999xxxxx`) |

## Reglas que el código impone

- **Point-in-time:** un documento está disponible en el cutoff `D` solo si su instante autoritativo es `<= D 23:59:59 UTC`
  (convención conservadora, pendiente de aprobación). La fecha de recuperación no importa si la disponibilidad está probada.
  Una fuente posterior al cutoff bloquea el pack; sin prueba (`NONE`) no puede sostener una afirmación material.
- **Evidencia:** un `FACT` solo puede apoyarse en SEC XBRL/filing, regulador o dato de mercado; lo que dice la empresa es
  `MANAGEMENT_STATEMENT`; un TAM nunca es `FACT`; una afirmación de competencia o moat necesita una fuente independiente
  del sujeto (el sell-side no cuenta); los cálculos se recalculan; no hay dependencias circulares; cada elemento central
  necesita una búsqueda registrada de evidencia contraria.
- **Ausente no es cero:** `MetricValue` solo admite `0.0` como `REPORTED_ZERO`; un TTM no puede venir de un fallback anual.
- **Distress:** `deep_coverage_assessed` es `PARTIAL` por defecto y `COMPLETE` está prohibido mientras `FAST-INC-03` esté
  abierta. `NO_BLOCKING_EVIDENCE_FOUND` nunca equivale a ausencia de distress.
- **Elegibilidad no es autorización:** `may_start_research` exige una referencia a una decisión humana.
- **Autoridad de política:** DEEP no incrusta hashes de política ni de runtime. El llamador aporta la evidencia desde el
  registro de gobernanza; un origen `CANONICAL` sin ella no se puede sellar.
- **Sintético:** `synthetic=true` ⇔ CIK `99999xxxxx`; un paquete sintético no puede ser `CANONICAL`.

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

## Decisiones de Dirección (DEC-20261030-041) y pendientes

**Decididas** (convención de frontera, independencia, licencias e integración):

1. Frontera point-in-time: instante autoritativo `<= corte 23:59:59 UTC`.
2. Independencia para competencia y moat: regulador, tercero independiente u otro emisor; el sell-side y el consenso no cuentan.
3. `deep/foundations` se integra en `main` por fast-forward (el push lo hace Dirección).
4. Fuentes de la v1: solo exhibits públicos de 8-K de la SEC; las transcripciones son un hueco declarado hasta autorizar una fuente con licencia.

**Pendientes:**

1. Vocabulario final de tipos epistémicos y jerarquía de fuentes (propuesta: los 9 tipos y 6 niveles actuales, sin pesos numéricos).
2. Conjunto obligatorio de evidencia documental de distress por perfil (`FAST-INC-03`, lo define Argon).
3. Resolución de `FAST-INC-01` y `FAST-INC-03` por Argon antes de la primera vertical.
4. Congelación de schemas (hoy todos son BORRADOR 0.1.0).
