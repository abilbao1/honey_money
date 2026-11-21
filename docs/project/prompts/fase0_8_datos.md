Vas a llevar a cabo la Fase 0.8 del proyecto federales: datos fiables para FAST.

## Contexto

Federales es una herramienta gratuita para investigar y seguir inversiones en empresas estadounidenses, para uso propio y de un grupo de amigos. No es asesoramiento financiero.

FAST es la primera parte del embudo:
- un **filtro** por estrategia (mid/large y small);
- un **Company Score** mecánico (hoy solo mid/large), con datos de SEC EDGAR y precios de Yahoo.

Las empresas seleccionadas pasan a DEEP, la valoración por escenarios con LLM.

Lee:
- `AGENTS.md`, que son las reglas de trabajo y son obligatorias;
- `docs/project/PROJECT_MEMORY.md`;
- `docs/project/ROADMAP.md` (Fase 0.8);
- **`docs/audits/fase0_7.md`**: el diagnóstico, con los hallazgos H1–H31, las decisiones tomadas y el alcance aprobado (sección 8);
- `docs/scoring/metodo_por_estrategia.md`, sobre todo la sección 6. Es la propuesta de método nuevo que se aplicará en la 0.9 y dice qué datos necesitará.

El autor no lee el código: juzga por resultados. Tus informes tienen que ser comprensibles sin mirar el código.

**Por qué esta fase.** El diagnóstico de la 0.7 encontró que las cifras extraídas del 10-K son exactas, pero que lo que se hace después con ellas falla:
- la deuda se infla al sumar etiquetas que se solapan;
- no se controla la antigüedad de los datos;
- el filtro no calcula el ROIC;
- el beneficio bruto depende de una sola etiqueta;
- se pierden las empresas con varias clases de acciones;
- filtro y score leen la fuente por separado, con definiciones distintas de cada métrica.

Además, el método del score se va a rediseñar en la 0.9, parametrizado por estrategia. Esta fase prepara la base para que ese método se construya sobre datos correctos **sin volver a tocar la extracción**.

## Objetivo

1. **Una sola extracción y un solo cálculo de cada métrica**, que usen a la vez el filtro y el score. Con eso desaparecen las dos extracciones y las tres listas de etiquetas (H14, H16, H31). La extracción:
   - tiene una lista de etiquetas propia en `config/`, sin depender de la función interna de edgartools (H15);
   - toma una etiqueta por fecha según precedencia, sin sumar sinónimos ni totales con sus partes (H1);
   - controla la antigüedad: un dato solo vale si es del último periodo de la empresa, con un trimestre de tolerancia (D1e, H2);
   - extrae siempre todos los conceptos (H3);
   - incluye en la deuda los convertibles, los bonos y el papel comercial (H6) y los arrendamientos financieros (D1f).
2. **Un catálogo de métricas.** Cada métrica tiene nombre, definición, ventana, unidad, fecha del dato y, cuando falta, el motivo (no viene, no aplica, dato antiguo, no se puede calcular). El catálogo es la única forma de que el filtro, el score y las estrategias pidan un dato. Si una estrategia nombra una métrica que no existe, la ejecución se para con un error claro.

   Debe incluir, como mínimo, lo que usan hoy el filtro y el score, más lo que pide la sección 6 de `docs/scoring/metodo_por_estrategia.md`:
   - valor de empresa;
   - flujos de inversión y de financiación;
   - recompras, dividendos y emisión de acciones;
   - activos medios y capital invertido;
   - las señales de variación tipo F-score;
   - series anuales de 5–6 años.

   Que añadir una métrica nueva más adelante sea barato.
3. **Etiquetas y mapeos corregidos** (H6, H9, H10), comprobando cada etiqueta nueva con un caso real.
4. **Datos que se calculan cuando no se declaran** (D1a–D1d):
   - beneficio bruto como ingresos menos coste de ventas;
   - beneficio operativo cuando la línea no existe, solo si las partidas cuadran;
   - capitalización de respaldo con acciones diluidas medias, con control de plausibilidad y aviso;
   - intereses pagados como respaldo del gasto por intereses.

   Además, la tolerancia de 52–53 semanas en el TTM (H13).
5. **Distress (D5).**
   - **Bloquean, con un máximo de 18 meses de antigüedad:** la quiebra (8-K Item 1.03), la salvedad del auditor sobre continuidad (going concern) y la liquidación.
   - **Se quitan los avisos falsos:** patrimonio negativo, Item 2.04 y las etiquetas XBRL de compromiso.
   - **Prueba:** al menos un test con un caso real de quiebra o going concern.
6. **Errores que no cambian el método:**
   - H8: cíclicas de small con la clave `revenues`;
   - H19: configuración que no hace nada (se aplica o se borra);
   - H27: etiquetas antiguas y umbrales escritos en plantillas;
   - H28: campos siempre vacíos.

   H29 son los restos locales fuera de git. Pide permiso al usuario antes de borrarlos.

**Lo que NO cambia en esta fase.** El método se queda como está hasta la 0.9:
- las reglas del filtro y sus umbrales;
- los componentes y pesos del score;
- un dato que falta sigue valiendo 0;
- la integridad contable;
- el umbral de 85;
- los dos motores de reglas;
- las reglas de bancos y aseguradoras.

Cambiarán los resultados porque los datos serán correctos. Por ejemplo, la rama B del filtro volverá a funcionar y entrarán EXEL, FICO y MELI. Eso es esperado y se explica, pero no se recalibra nada.

## Criterios de éxito (los comprueba la auditoría de cierre)

- Filtro y score leen una sola extracción y usan las mismas métricas. No queda código de la extracción antigua.
- El contraste con el 10-K del Anexo B de la 0.7 queda como test, deuda incluida, y pasa. Por ejemplo: Apple 80.111 M$ de deuda, Microsoft 40.294 M$ más sus arrendamientos financieros.
- Cada métrica del catálogo tiene su cobertura medida en el universo, en las supervivientes y en las puntuadas, con el motivo de lo que falta.
- El distress bloquea en un caso real y no da los falsos positivos de la 0.7 (AMD, FSS, LRCX, ADSK, HQY, TDG, FICO, TENB).
- Comparación antes/después con la salida de hoy (2026-11-21): qué empresas entran o salen del filtro y de DEEP, y por qué. Cada diferencia se explica.
- Ejecución completa online y offline. El test «incremental = completa» sigue en verde. Los tiempos no empeoran de forma apreciable.
- Tests en verde.

## Indicaciones específicas

- **Autonomía.** Tienes más detalle que quien escribe esto. Decide el orden, el cómo y la estructura del catálogo. Lo de arriba es contexto y objetivos, no una lista de pasos. Si encuentras un problema de datos que no está en la 0.7, inclúyelo si está dentro del objetivo y explícalo en el informe.
- **Decisiones metodológicas.** No cambies reglas, pesos, curvas ni umbrales. Si una corrección de datos obliga a decidir algo de método, pregunta.
- **Sin legado.** La extracción antigua, `TAG_PRECEDENCE`, la lista del adaptador y la dependencia de la función interna de edgartools se borran en cuanto la nueva está verificada.
- **Datos reales.** Para comprobar etiquetas y casos, consulta la SEC respetando sus límites. Los scripts temporales van al directorio temporal de la sesión, no al repo.
- **Paradas obligatorias:**
  1. el plan inicial;
  2. la auditoría de cierre (`docs/audits/fase0_8.md`).
- **Fuera de alcance:**
  - el método nuevo de la 0.9 (no programes pilares, penalizaciones ni eje de precio, solo los datos que necesitarán);
  - el coste de capital;
  - la base de datos local;
  - DEEP.

## Git

Trabaja sobre `main`. Si tu sesión está en otra rama o worktree, fusiónala en `main` al cerrar y bórrala. Haz commits locales durante la fase. El push solo se hace cuando el usuario apruebe la auditoría de cierre.

## Tu primera respuesta

Confirma en pocas líneas que has entendido el objetivo. Después revisa la extracción, las métricas y el diagnóstico de la 0.7, y presenta tu plan:
- cómo vas a construir la extracción única y el catálogo;
- en qué orden vas a sustituir lo antiguo sin romper la ejecución;
- cómo vas a verificar cada paso;
- qué decisiones prevés que tendrás que consultar.

No modifiques código hasta que el plan esté aprobado.
