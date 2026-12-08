# Instrucciones de trabajo

Válidas para cualquier sesión o agente (Claude Code, Antigravity u otro) que trabaje en este repositorio.

**Prevalencia:** si cualquier documento antiguo (en el repo o en el tag `pre-cleanup`) contradice este fichero, prevalece este fichero. Las prioridades están en `docs/project/ROADMAP.md`.

## Antes de empezar

1. Lee `docs/project/PROJECT_MEMORY.md` (visión, decisiones vigentes) y `docs/project/ROADMAP.md` (tareas y prioridades).
2. Trabaja dentro del objetivo de la fase asignada. Si descubres algo fuera de ese objetivo, anótalo en tu informe; no lo arregles por tu cuenta.
3. **Solo la sesión central edita `PROJECT_MEMORY.md` y `ROADMAP.md`.** Las demás sesiones proponen cambios en su informe.

## Autonomía de las sesiones

Cada fase se encarga con **contexto, objetivo y criterios de éxito**, no con una lista cerrada de pasos. La sesión que la ejecuta tiene más detalle que quien la encarga, así que:
- decide el cómo y el orden; la lista del roadmap es orientativa;
- si encuentra problemas, soluciones mejores u optimizaciones no previstas, las aplica cuando están dentro del objetivo de la fase y las explica en el informe;
- para solo en tres casos: al presentar su plan inicial, ante una decisión metodológica (principio 8) y en la auditoría de cierre.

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
- Hashes o sellos como mecanismo de "gobernanza" (sellar documentos, políticas o resultados). Un hash solo se admite cuando tiene una función técnica real, por ejemplo detectar si un fichero descargado ha cambiado o servir de clave de caché.
- Ficheros duplicados con sufijos como `_corrected`, `_reassessed`, `_v4_1`, `_final`, `_real`. Se edita el original; las versiones las gestiona git.
- Scripts de un solo uso en `scripts/`. Si hace falta uno temporal, va al directorio temporal de la sesión y no se sube.
- Ficheros en la raíz del repositorio, aparte de los indicados en "Estructura".
- Tests que comprueban el proceso (hashes, existencia de manifiestos, estados de gobernanza) en lugar del comportamiento.
- Códigos internos de trabajo (`WP-H9A`, `DEC-…`, `H8C`) en nombres de ficheros, código o commits.

## Estructura

```
AGENTS.md  CLAUDE.md  README.md  pyproject.toml  requirements.txt  .env.example  .gitignore
src/<modulo>/      código (screening, scoring, deep, technical, portfolio, news, ui…)
tests/<modulo>/    tests espejo de src
config/            estrategias y políticas (JSON/YAML versionados por número, sin hashes)
data/              datos locales; fuera de git salvo fixtures pequeñas
docs/project/      memoria y roadmap (sesión central)
docs/audits/       un documento por auditoría de cierre de fase
docs/<modulo>/     diseño de un módulo, si hace falta (corto)
```

- Paquetes actuales de `src/`: `screening` (filtro), `scoring` (Company Score), `fetch` (descargas), `deep`; `pipeline.py` orquesta y `cli.py` define el comando.
- Un único comando, `federales`, con un subcomando por etapa (`screen`, `score`, `run`, `fetch`…). Las etapas nuevas se añaden como subcomandos. La interfaz local usa FastAPI y Jinja2 y delega la lógica de negocio en la librería.
- Una política o estrategia nueva sustituye a la anterior en el mismo fichero con la versión incrementada, salvo que el usuario pida conservar ambas.

## Código

- Python ≥ 3.12. El entorno fijado en `requirements.txt` se verifica con Python 3.14. Identificadores y comentarios en inglés. Documentación y comunicación con el usuario en español.
- Funciones pequeñas y legibles. Modelos de datos con pydantic donde haya un contrato real entre etapas, no por defecto.
- Dependencias: usar las ya presentes (pandas, pyarrow, pydantic, httpx/requests, yfinance, fastapi…). Una nueva solo si ahorra código propio claramente, y se dice en el informe.
- `requirements.txt` en UTF-8, sincronizado con `pyproject.toml`.
- Secretos solo en `.env`, nunca en el código ni en git. Toda variable nueva se añade a `.env.example`.

## Configuración y reproducibilidad

Estas reglas salen de los problemas encontrados en la Fase 0.

- **La configuración es la única fuente de los parámetros económicos.** Reglas de filtro, umbrales, pesos, curvas y versiones de estrategia viven en `config/` y el código los lee de ahí. Nunca se duplican ni se escriben como literales en Python, tampoco las etiquetas de versión que llegan a la salida. Si encuentras uno escrito en el código, anótalo en tu informe.
- **Todo dato de entrada tiene un productor en el repo.** Cualquier fichero que lea el pipeline debe poder regenerarse con un subcomando de `federales` (normalmente `fetch`) para cualquier fecha. No se admiten ficheros creados a mano ni por scripts que ya no existen.
- **El código de producción nunca lee de `tests/`.** Los fixtures son solo para los tests.
- **Comparación con la salida de referencia.** Todo cambio que toque `screening`, `scoring` o los datos de entrada se verifica con los tests golden y con una ejecución completa comparada con la salida de referencia. Cualquier diferencia se explica en el informe. Una diferencia que no se busca es un error, y una buscada necesita aprobación del usuario. Cambiar la versión de una dependencia cuenta como un cambio de este tipo (las versiones están fijadas porque pandas o edgartools alteran métricas).
- **Las ejecuciones guardan lo que las hace reproducibles:** fecha de corte, versión de la estrategia, versión de la política y versión del código (commit).

## Datos y servicios externos

- **SEC EDGAR**: fuente principal de fundamentales, 8-K, Form 4, 13D/G. Respetar sus límites de peticiones y la cabecera User-Agent.
- **Twelve Data**: plan gratuito; caché local obligatoria; pedir el histórico OHLC y calcular los indicadores en local.
- **LLM**: sin API de pago. Toda petición pasa por `src/deep/llm.py` a la cola `data/deep/queue/`; la contesta el asistente de la suscripción del usuario (Codex o Claude Code, lanzado por `src/deep/agent.py`) con la skill `deep-llm`. Pasar los documentos en el prompt y exigir citas.
- **Embudo**: cada etapa solo procesa lo que ha superado la anterior. No ejecutar DEEP ni pedir datos técnicos sobre todo el universo.
- Los resultados que dependan de una fecha guardan esa fecha (point-in-time), sin más maquinaria.

## Tests

- Tests de comportamiento: cálculos con casos conocidos, parsers, filtros, contratos entre etapas.
- Al tocar código, ejecutar los tests del módulo afectado; la suite completa, en la auditoría de cierre.
- Fixtures pequeñas; nada de copias grandes de datos reales en `tests/`.
- Los tests que llaman a servicios externos van marcados y no se ejecutan por defecto. Los que necesitan los snapshots de `data/` llevan la marca `local_data` y se saltan si faltan.
- Ningún test escribe dentro del repositorio: usa carpetas temporales.

## Git

- **Una sola línea de trabajo: `main`.** Se trabaja una fase cada vez, sin sesiones en paralelo. Si la herramienta abre la sesión en otra rama o worktree, esa rama se fusiona en `main` al cerrar la fase y después se borra.
- **Durante la fase:** commits locales como puntos de control, cada vez que algo verificado funciona. Así se puede volver atrás si un cambio rompe algo. No se hace push.
- **Al cerrar la fase** (auditoría de cierre aprobada por el usuario): fusión en `main` y push a `origin`. Es el único momento en que se publica.
- Mensajes de commit descriptivos en lenguaje normal. Sin PR.

## Al terminar una tarea

Informe breve, en español y sin jerga, para alguien que no lee el código:
- qué se ha hecho y cómo se ha comprobado (qué tests, qué ejecución);
- qué ha quedado pendiente o sin verificar;
- decisiones que el usuario debería conocer o validar;
- cosas fuera de alcance detectadas, para que la sesión central las incorpore al roadmap.

## Aviso al usuario final

La herramienta no es asesoramiento financiero. Usar siempre el lenguaje de "cumple los criterios de la estrategia" o "rango de valor estimado", nunca "comprar" o "vender".
