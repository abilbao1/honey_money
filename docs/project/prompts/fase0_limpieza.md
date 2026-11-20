Vas a llevar a cabo la Fase 0 del proyecto federales: limpieza y auditoría de lo existente.

## Contexto

Federales es una herramienta gratuita para gestionar inversiones en empresas estadounidenses, para uso propio y de un grupo de amigos. No es asesoramiento financiero. Cubrirá todas las fases: estrategia, investigación, valoración, entrada, portfolio, watchlist y seguimiento de noticias.

Hoy funciona la fase FAST, que es un embudo de dos etapas: un filtro preliminar por estrategia y un motor mecánico de scoring en Python, con datos de SEC EDGAR. Después vendrán DEEP (valoración por escenarios con LLM), el análisis técnico, la interfaz, el portfolio y las noticias.

FAST funciona, pero está enterrado bajo una capa burocrática acumulada durante el desarrollo con agentes:

- unas 63k líneas en `src`, 48k en tests y 28k en scripts;
- más de 130 JSON y MD de auditorías y veredictos en la raíz;
- 244 sellos criptográficos y unos 220 ficheros de gobernanza (mandatos, ledgers, recibos);
- scripts versionados (`_v4_1`, `_v4_2`…), módulos duplicados y código que ningún entrypoint alcanza.

El autor no revisa el código: trabaja por resultados. Por eso el código tiene que ser pequeño y legible, y su corrección debe poder comprobarse ejecutándolo.

Lee antes de nada `AGENTS.md`, `docs/project/PROJECT_MEMORY.md` y `docs/project/ROADMAP.md` (Fase 0). Las reglas de `AGENTS.md` prevalecen sobre cualquier documento antiguo del repositorio. Las decisiones de `governance/director_decisions.jsonl` y `governance/current_state.json` no bloquean nada.

## Objetivo

Al terminar, el repositorio debe contener **solo lo que hace funcionar el producto**: el filtro (dos estrategias), el motor de scoring (mid/large growth), sus datos de configuración, los tests que protegen su comportamiento y la documentación mínima.

Además, debe cumplir tres condiciones:

- **Produce los mismos resultados que antes de la limpieza.**
- Cualquier persona puede instalarlo y ejecutarlo siguiendo el README.
- Está listo para que se construya DEEP encima.

La lista de tareas del roadmap es orientativa. Durante la auditoría aparecerán más problemas y mejoras. Lo que manda es el objetivo y el método.

## Método

**1. Entorno y línea base.** Antes de tocar nada:
- Crea el entorno (`.venv`, `pip install -e .[test]`) y ejecuta la suite de tests. Anota cuántos pasan, cuántos fallan y por qué.
- Ejecuta FAST de extremo a extremo con los datos locales, offline, igual que la ejecución canónica H8 (2026-10-08). Guarda su salida (población, scores por empresa, estados) como **salida de referencia** fuera del árbol del repositorio.
- Crea el tag git `pre-cleanup`.

**2. Mapa de lo vivo.** Determina qué código está realmente vivo: lo que se alcanza desde los entrypoints productivos (filtro, scoring, reporter) siguiendo los imports, más los datos y configuración que esos módulos leen. Todo lo demás es candidato a salir. Un nombre, un comentario o un documento no prueban que algo se use: solo cuenta lo que se alcanza desde un entrypoint.

**3. Plan de limpieza.** Clasifica cada carpeta y grupo de ficheros como:
- *producto* (se queda);
- *por reescribir* (se queda, pero se simplifica);
- *fuera* (se borra; el tag lo conserva).

Escribe el plan en `docs/project/plan_limpieza.md`, con:
- la clasificación;
- el orden de ejecución;
- los hallazgos que requieren decisión del usuario.

**Detente aquí y espera la aprobación del usuario.**

**4. Ejecución por cortes pequeños.** Cada corte (un módulo, un grupo de scripts, una carpeta) sigue siempre el mismo ciclo:
1. borrar o simplificar;
2. ejecutar los tests;
3. ejecutar FAST y comparar con la salida de referencia;
4. commit.

Si la salida cambia, el corte se revisa antes de seguir. Nunca se acumulan varios cortes sin verificar.

**5. Hallazgos durante el trabajo.** Mantén un único registro en `docs/project/hallazgos_fase0.md`. Cada problema o mejora que encuentres va en una línea con su clasificación:
- **Arreglar ya:** errores técnicos claros (imports rotos, rutas a repositorios antiguos, duplicados). Se corrigen dentro del corte correspondiente.
- **Decisión del usuario:** cualquier cosa que cambie un resultado económico (fórmulas, pesos, umbrales, componentes del score). No se toca sin aprobación.
- **Para más adelante:** mejoras que no son de esta fase. Pasan al roadmap.

**6. Auditoría de cierre.** Al final, verifica y documenta en `docs/audits/fase0.md`:
- tests en verde;
- FAST igual a la referencia, o diferencias explicadas y aprobadas;
- instalación limpia desde cero siguiendo el README;
- ausencia de referencias a código borrado;
- raíz limpia;
- tamaño antes y después (líneas, ficheros).

## Reglas

- **Sin legado.** Lo que se sustituye o deja de usarse se borra. No se crean carpetas `legacy` ni `archive`, ni flags de compatibilidad: el tag `pre-cleanup` es el archivo.
- **No se crea burocracia nueva.** Los únicos documentos de esta fase son el plan, el registro de hallazgos y la auditoría de cierre. Nada de manifiestos, sellos, veredictos ni JSON de evidencia.
- **La gobernanza antigua sale entera:** `governance/`, `data/seals/`, los JSON y MD de la raíz, y las skills y agentes de `.agents/` que impongan sellos, mandatos o reconciliaciones, salvo lo que el código vivo lea de verdad. En ese caso se mueve a `config/` o `data/` y se simplifica.
- **Los tests prueban el comportamiento.** Los que comprueban hashes, manifiestos, sellos o estados de gobernanza se eliminan. Los que prueban cálculos, parsers y filtros se quedan.
- **El contenido económico no se toca sin preguntar.** Puedes reorganizar libremente el código y los ficheros de política, pero sin cambiar su contenido económico.
- **Sobre `src/deep`:** existe un módulo inicial de una conversación previa (intake, `fast_reader`, hashing, registry…). Evalúalo con el mismo criterio: lo que sirva como entrada de DEEP desde FAST se queda simplificado, y la maquinaria de sellos y hashes sale.
- **Sobre `src/llm`:** es el router de LLM (Groq y Gemini) que DEEP usará. Consérvalo aunque hoy no se alcance, y simplifícalo si hace falta.
- **Git:** trabaja en una rama propia. No hagas push ni merge sin que el usuario lo pida.

## Hallazgos ya conocidos

Verifica que siguen vigentes; están en el roadmap, tarea 0.10:

- `accounting_and_disclosure_integrity` en el motor FAST devuelve 90 / UNQUALIFIED_CLEAN a todas las empresas sin leer ningún filing, y tiene un diccionario ticker→auditor codificado a mano. Es una **decisión del usuario**: eliminar el componente o implementarlo de verdad.
- La cobertura de distress "COMPLETE" solo indica que existe Company Facts. Las señales documentales no las produce ningún proceso.
- La política `fast_scoring_v2_1_1.json` dice `rc1` / no autorizada, mientras que la gobernanza la da por ratificada. Hay que dejarla como la versión productiva, sin estados contradictorios.
- Quedan referencias a `../investment_os` y `sys.path.append`, y hay módulos no alcanzables (`src/orchestration`, `src/orchestrator`, `src/synthesizer`, `src/business`, `src/growth_moat`).

## Tu primera respuesta

No toques nada todavía. Confirma en pocas líneas que has entendido el objetivo y el método. Después haz los pasos 1 y 2 (entorno, línea base y mapa de lo vivo), que no modifican el repositorio salvo el tag. Termina presentando el plan del paso 3 para su aprobación.
