# Memoria del proyecto

> **Solo la edita la sesión central.** Las demás sesiones la leen como contexto, pero no la modifican; si una decisión suya cambia el rumbo, la proponen a la sesión central.
> Se actualiza cada vez que se toma una decisión que altera el rumbo del proyecto. Las decisiones nuevas se añaden al registro (sección 7); si una invalida otra anterior, se marca la anterior como sustituida.

Última actualización: 2026-11-19

---

## 1. Objetivo

Una herramienta **gratuita** que reúna todo lo que un inversor particular necesita para seguir sus inversiones en todas las fases: definir una estrategia, investigar empresas, valorarlas, decidir la entrada, mantener portfolio y watchlist, y estar informado de lo relevante (noticias, insiders, resultados), **sin información que no necesite**.

No es asesoramiento financiero. La herramienta aplica los criterios que define el usuario; su lenguaje es "cumple tus criterios" o "rango de valor estimado", nunca "compra X". Toda inversión conlleva riesgo y así se indicará al usarla.

## 2. Usuarios y alcance

- Uso propio y de un grupo de amigos. **No se distribuye públicamente.** Cada usuario usa sus propias claves gratuitas (LLM, Twelve Data).
- **Solo empresas estadounidenses** (datos de SEC EDGAR).
- El autor trabaja con "vibe coding": no revisa el código línea a línea. Por eso el código debe ser pequeño, legible y verificable por resultados.

## 3. Arquitectura funcional

**Embudo de tres etapas.** Cada etapa reduce el número de empresas que pasan a la siguiente, para ahorrar cómputo, llamadas al LLM y llamadas a Twelve Data:

1. **Filtro preliminar**: criterios mínimos definidos por la estrategia. *(Hecho: estrategias small asymmetry y mid/large growth.)*
2. **Motor mecánico de scoring** (Python, determinista). *(Hecho solo para mid/large growth.)* Las etapas 1 y 2 forman la fase **FAST**.
3. **DEEP**: valoración por escenarios con apoyo de LLM. *(Pendiente.)*

Después del embudo:

FAST → DEEP (escenarios y `maximum_acceptable_price`) → Técnico (cuándo y cómo entrar) → Diario y portfolio (seguimiento) → Noticias y resultados (actualizan el estado de la tesis)

**La estrategia gobierna todas las etapas**: criterios de filtro, pesos del scoring, qué busca DEEP, reglas de entrada, venta y alertas.

## 4. Decisiones de diseño vigentes

### DEEP
- Objetivo honesto: **estimaciones a largo plazo**, no predicción del corto plazo.
- Tres escenarios: **bajista, normal y alcista**, cada uno con un valor por acción.
- **El LLM no produce números finales.** Propone *supuestos* por escenario (crecimiento, márgenes, reinversión…), cada uno justificado con cita a la fuente (moat, demanda, innovación, visión de futuro).
- **Python calcula** el DCF de cada escenario, el precio objetivo y el **DCF inverso** (crecimiento implícito en el precio actual).
- **Dos pasadas del LLM**: (1) propone los supuestos; (2) hace de abogado del diablo sobre el escenario normal.
- **Métrica de comparación entre empresas**: diferencia entre la caída del escenario bajista y la media de los escenarios normal y alcista.
- **Probabilidades por escenario: sí se permiten**, sabiendo que son estimaciones. Cada probabilidad debe indicar en qué se basa (evidencia, supuestos y razonamiento).
- Primera empresa de validación propuesta: Fortinet (FTNT), por ser operativa, comprensible, con competencia identificable y de una sola clase de acciones.
- Sin transcripciones en la v1 (copyright y falta de una fuente gratuita); la v1 usa filings de la SEC.
- Al LLM siempre se le pasan los documentos; nunca se le pregunta "de memoria".
- Antes de construir, revisar la valoración que ya existe en FAST (`config/policies/fast_valuation_*`, `fast_wacc_v1`, FCFF).

### Modelos de lenguaje
- Modelos gratuitos (gpt-oss, Qwen, etc.). Proveedor principal actual: Groq (`openai/gpt-oss-120b`), con Gemini de respaldo (ver `.env.example`).
- El proveedor se cambia por configuración, porque los planes gratuitos cambian a menudo.

### Análisis técnico
- El proyecto `tecnica` (separado) se integrará como módulo de federales, tras corregir sus fallos (ver Roadmap, fase 2).
- Python calcula el perfil técnico determinista; un agente diseña el plan de entrada por tramos sin superar nunca el `maximum_acceptable_price` que viene de DEEP.
- Twelve Data con caché local; los indicadores se calculan en local a partir del histórico OHLC.

### Diario de inversión
- Guarda la tesis, la entrada, qué la debilitaría, el estado de la tesis y un histórico de cambios.
- Se actualiza con noticias materiales y con cada publicación de resultados.
- El histórico permite analizar las decisiones después.

### Interfaz
- Empezar con **Streamlit**, como capa fina sobre una librería Python y una base de datos local. Si más adelante hace falta algo más profesional, solo se cambia esa capa.

### Funcionalidades acordadas para más adelante
- Resumen semanal (en vez de notificaciones constantes).
- Calendario de resultados, dividendos y fechas relevantes.
- Registro de resultados del propio motor frente a un índice.

## 5. Principios de desarrollo

Detallados en `AGENTS.md`. En resumen: desarrollo vertical con revisión mínima durante el trabajo; auditoría profunda solo al cerrar cada fase; limpieza y orden; nada de burocracia (sellos, veredictos, manifiestos).

## 6. Estado actual (2026-11-20)

- **Fase 0 cerrada.** FAST queda en unas 24.700 líneas en `src` y 113 ficheros versionados, con un único comando `federales` (`screen`, `score`, `run`, `fetch`). Produce los mismos resultados a 2026-10-08. Está en la rama `claude/federales-fase-0-cleanup-5d2021`, sin fusionar; el tag `pre-cleanup` solo existe en local.
- **Limitaciones conocidas:** FAST solo es reproducible a 2026-10-08, porque faltan productores para tres snapshots de entrada. Una ejecución completa tarda unos 12 minutos. Solo el 26 % del universo tiene SIC.
- **Prioridad actual: Fase 0.5 (FAST rápido y actualizable).** Ver `docs/project/ROADMAP.md`.
- `tecnica` (unas 2.400 líneas, limpio) tiene cuatro fallos conocidos: beta falsa, secciones vacías, `requirements.txt` con codificación rota y `__pycache__` en git.

## 7. Registro de decisiones

| Fecha | Decisión |
|---|---|
| 2026-11-19 | Esta sesión es la **sesión central**: conoce la visión general, organiza el desarrollo y es la única que edita esta memoria y el roadmap. |
| 2026-11-19 | Herramienta solo para el autor y sus amigos; no se distribuye. Solo empresas de EE. UU. |
| 2026-11-19 | Desarrollo vertical con revisión mínima; auditoría profunda solo al cerrar cada fase. La gobernanza antigua (`.agents/rules`, `governance/`, sellos) queda sustituida por `AGENTS.md` y se retirará en la Fase 0. |
| 2026-11-19 | Orden de fases: limpieza y auditoría → DEEP → técnico → interfaz/portfolio/diario → estrategias → noticias/calendario → registro del motor. |
| 2026-11-19 | DEEP: tres escenarios; el LLM da supuestos con cita, Python calcula DCF, DCF inverso y precio objetivo; dos pasadas del LLM; métrica de asimetría sin probabilidades. |
| 2026-11-19 | LLM gratuitos (gpt-oss, Qwen…), con el proveedor configurable. |
| 2026-11-19 | `tecnica` se integra como módulo de federales tras corregir sus fallos (todavía no). |
| 2026-11-19 | Interfaz inicial en Streamlit como capa fina. |
| 2026-11-19 | Retiradas las reglas `.agents/rules/00_project_governance.md` y `06_reporting_contract.md`; sus partes útiles (datos reales, identidad por CIK, decisiones metodológicas del usuario) pasan a `AGENTS.md`. |
| 2026-11-19 | Regla "sin legado": el código sustituido se borra en cuanto se comprueba que la corrección funciona. |
| 2026-11-19 | DEEP: se permiten probabilidades por escenario, indicando en qué se basan (sustituye a "sin probabilidades"). |
| 2026-11-20 | Fase 0 cerrada. Decisiones aplicadas en ella: se mantiene `accounting_and_disclosure_integrity` (ya lee el snapshot documental de la SEC; el hallazgo de que daba 90 a todas estaba superado); política única `config/policies/fast_scoring.json` 2.1.1; dependencias con versión exacta; la valoración experimental se borra y su inventario queda para DEEP. |
| 2026-11-20 | Nueva Fase 0.5 antes de DEEP: rendimiento (mejoras rápidas, almacén de hechos en Parquet, caché por empresa), productores de todos los datos de entrada y ejecución incremental, con salida idéntica a la ejecución completa. No se carga todo `companyfacts` en memoria: se convierte una sola vez a formato columnar. |
| 2026-11-20 | Nuevas reglas en `AGENTS.md`: la configuración es la única fuente de los parámetros; todo dato de entrada tiene un productor en el repo; producción no lee de `tests/`; los cambios en screening o scoring se comparan con la salida de referencia. |
| 2026-11-20 | FAST se cierra en la Fase 0.5, antes de DEEP. Su alcance se amplía a: sector correcto para todo el universo, estrategia completamente desacoplada del código y selección para DEEP configurable por el usuario (por defecto, score ≥ 80). |
| 2026-11-20 | Al terminar el desarrollo, `run` descargará por defecto lo último de la SEC y actualizará de forma incremental. El modo offline con fecha de corte queda para reproducir ejecuciones pasadas. |
| 2026-11-20 | Hashes: se admiten los que tienen función técnica (detectar cambios en descargas, claves de caché); se quitan los de "gobernanza". |
| 2026-11-20 | Git: una sola línea de trabajo (`main`) y una fase cada vez. Commits locales como puntos de control; fusión y push solo al cerrar una fase. |
| 2026-11-20 | Las fases se encargan con contexto, objetivo y criterios de éxito, sin pasos cerrados. La sesión que ejecuta tiene autonomía para decidir el cómo y para aplicar mejoras dentro del objetivo. |
| 2026-11-19 | Existe una conversación previa de DEEP con una arquitectura de 9 etapas selladas, mandatos y ejecución mediante sesiones de Claude Code. Se reencauza tras la Fase 0: dos pasadas de LLM gratuito vía `src/llm`, sin sellos ni mandatos. |
