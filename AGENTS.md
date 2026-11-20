# Instrucciones de trabajo

Válidas para cualquier sesión o agente (Claude Code, Antigravity u otro) que trabaje en este repositorio.

**Prevalencia:** si algo de `governance/`, `.agents/agents/`, `.agents/skills/` o cualquier documento antiguo contradice este fichero, prevalece este fichero. Esa gobernanza antigua está pendiente de retirarse (Roadmap, Fase 0). Las decisiones antiguas de `governance/director_decisions.jsonl` no bloquean ningún trabajo: las prioridades están en `docs/project/ROADMAP.md`.

## Antes de empezar

1. Lee `docs/project/PROJECT_MEMORY.md` (visión, decisiones vigentes) y `docs/project/ROADMAP.md` (tareas y prioridades).
2. Trabaja solo en la tarea asignada. Si descubres algo fuera de alcance, anótalo en tu informe final; no lo arregles por tu cuenta.
3. **Solo la sesión central edita `PROJECT_MEMORY.md` y `ROADMAP.md`.** Las demás sesiones proponen cambios en su informe.

## Principios

1. **Desarrollo vertical.** Cada tarea entrega algo que funciona de punta a punta (datos → cálculo → salida), aunque sea pequeño. No se construyen capas "por si acaso".
2. **Revisión mínima durante el desarrollo.** Mientras se trabaja en una fase no se generan auditorías, veredictos ni reconciliaciones. Se escribe código, se prueba con tests focalizados y se sigue.
3. **Auditoría profunda solo al cerrar una fase.** Es la única parada formal: verifica que la fase cumple su objetivo y produce **un único documento** en `docs/audits/<fase>.md`.
4. **Limpieza y orden.** Menos código es mejor. Antes de crear un fichero, comprueba si ya existe algo que lo haga.
5. **Sin legado.** Cuando una corrección o una versión nueva sustituye a código antiguo, y se ha comprobado que funciona (tests y ejecución real), el código antiguo **se borra en la misma tarea**. No se dejan versiones paralelas, carpetas `legacy`, flags de compatibilidad ni "fallbacks" al código viejo. Git ya guarda la historia.
6. **Números en Python, criterio en el LLM.** Todo cálculo (scores, DCF, precio objetivo, indicadores) es Python determinista. El LLM interpreta documentos y propone supuestos, siempre con cita a la fuente, y nunca produce las cifras finales.
7. **Datos reales, no recordados.** Toda cifra que se presente como resultado sale de una ejecución o de un fichero de datos, nunca de memoria ni de una conversación anterior. Las empresas se identifican por CIK (el ticker es un atributo de mercado).
8. **Las decisiones metodológicas son del usuario.** Fórmulas, pesos, umbrales, métricas y criterios de las estrategias no se inventan ni se cambian sin preguntar. Para todo lo demás (estructura del código, nombres, librerías estándar), decide y sigue.

## Prohibido (es lo que generó el exceso actual)

- Crear ficheros de auditoría, veredicto, manifiesto, sello, recibo, ledger o "evidencia" fuera de la auditoría de cierre de fase.
- Hashes o sellos criptográficos de documentos, políticas o resultados.
- Ficheros duplicados con sufijos como `_corrected`, `_reassessed`, `_v4_1`, `_final`, `_real`. Se edita el original; las versiones las gestiona git.
- Scripts de un solo uso en `scripts/`. Si hace falta uno temporal, va al directorio temporal de la sesión y no se sube.
- Ficheros en la raíz del repositorio, aparte de los indicados en "Estructura".
- Tests que comprueban el proceso (hashes, existencia de manifiestos, estados de gobernanza) en lugar del comportamiento.
- Códigos internos de trabajo (`WP-H9A`, `DEC-…`, `H8C`) en nombres de ficheros, código o commits.

## Estructura

```
AGENTS.md  CLAUDE.md  README.md  pyproject.toml  requirements.txt  .env.example  .gitignore
src/<modulo>/      código (screening, scoring, deep, technical, portfolio, news, llm, ui…)
tests/<modulo>/    tests espejo de src
config/            estrategias y políticas (JSON/YAML versionados por número, sin hashes)
data/              datos locales; fuera de git salvo fixtures pequeñas
docs/project/      memoria y roadmap (sesión central)
docs/audits/       un documento por auditoría de cierre de fase
docs/<modulo>/     diseño de un módulo, si hace falta (corto)
```

- Un punto de entrada (CLI) por etapa. La interfaz (Streamlit) es una capa fina que llama a la librería; no contiene lógica de negocio.
- Una política o estrategia nueva sustituye a la anterior en el mismo fichero con la versión incrementada, salvo que el usuario pida conservar ambas.

## Código

- Python ≥ 3.11. Identificadores y comentarios en inglés; documentación y comunicación con el usuario en español.
- Funciones pequeñas y legibles. Modelos de datos con pydantic donde haya un contrato real entre etapas, no por defecto.
- Dependencias: usar las ya presentes (pandas, pyarrow, pydantic, httpx/requests, edgartools, tenacity…). Una nueva solo si ahorra código propio claramente, y se dice en el informe.
- `requirements.txt` en UTF-8, sincronizado con `pyproject.toml`.
- Secretos solo en `.env`, nunca en el código ni en git. Toda variable nueva se añade a `.env.example`.

## Datos y servicios externos

- **SEC EDGAR**: fuente principal de fundamentales, 8-K, Form 4, 13D/G. Respetar sus límites de peticiones y la cabecera User-Agent.
- **Twelve Data**: plan gratuito; caché local obligatoria; pedir el histórico OHLC y calcular los indicadores en local.
- **LLM**: siempre a través de `src/llm` (proveedor configurable; hoy Groq con gpt-oss). Pasar los documentos en el prompt y exigir citas. Respetar los límites del plan gratuito.
- **Embudo**: cada etapa solo procesa lo que ha superado la anterior. No ejecutar DEEP ni pedir datos técnicos sobre todo el universo.
- Los resultados que dependan de una fecha guardan esa fecha (point-in-time), sin más maquinaria.

## Tests

- Tests de comportamiento: cálculos con casos conocidos, parsers, filtros, contratos entre etapas.
- Al tocar código, ejecutar los tests del módulo afectado; la suite completa, en la auditoría de cierre.
- Fixtures pequeñas; nada de copias grandes de datos reales en `tests/`.
- Los tests que llaman a servicios externos van marcados y no se ejecutan por defecto.

## Git

- Una rama por tarea; commits pequeños con mensajes descriptivos en lenguaje normal.
- No hacer commit, push ni PR sin que el usuario lo pida.

## Al terminar una tarea

Informe breve, en español y sin jerga, para alguien que no lee el código:
- qué se ha hecho y cómo se ha comprobado (qué tests, qué ejecución);
- qué ha quedado pendiente o sin verificar;
- decisiones que el usuario debería conocer o validar;
- cosas fuera de alcance detectadas, para que la sesión central las incorpore al roadmap.

## Aviso al usuario final

La herramienta no es asesoramiento financiero. Usar siempre el lenguaje de "cumple los criterios de la estrategia" o "rango de valor estimado", nunca "comprar" o "vender".
