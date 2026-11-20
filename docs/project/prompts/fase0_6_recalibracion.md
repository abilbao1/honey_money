Vas a llevar a cabo la Fase 0.6 del proyecto federales: la recalibración del Company Score.

## Contexto

Federales es una herramienta gratuita para investigar y seguir inversiones en empresas estadounidenses, para uso propio y de un grupo de amigos. No es asesoramiento financiero.

FAST es la primera parte del embudo:
- un filtro por estrategia;
- un motor mecánico de scoring, el Company Score, solo para mid/large.

Las empresas con score ≥ 80 y cobertura HIGH pasan a DEEP, la valoración por escenarios con LLM, que es la siguiente fase. Por eso conviene que el score esté bien calibrado antes.

FAST acaba de quedar cerrado (Fase 0.5): es rápido, incremental y reproducible, y toda la estrategia vive en `config/`. Lee:
- `AGENTS.md`, que son las reglas de trabajo y son obligatorias;
- `docs/project/PROJECT_MEMORY.md`;
- `docs/project/ROADMAP.md` (Fase 0.6);
- `docs/audits/fase0_5.md`, sobre todo «Decisiones que debes validar».

El autor no lee el código: juzga por resultados. Tus informes tienen que ser comprensibles sin mirar el código.

**El problema.** Durante el desarrollo antiguo, la gobernanza dio por "promovidas" mejoras de metodología que nunca se programaron. La política y los manifiestos las describían, pero el motor hacía otra cosa. La Fase 0.5 lo destapó y dejó en `config/` solo lo que se aplica de verdad. Ahora toca decidir qué parte de lo diseñado se incorpora.

## Objetivo

Que el Company Score aplique la metodología que el usuario aprueba, decidida **con cifras reales** y no con los documentos antiguos. Concretamente:

1. **Ponderación por antigüedad (Opción C).** Es lo que más interesa al usuario. Los años recientes pesan más al calcular las métricas multianuales:
   - por año, del más reciente al más antiguo: 35, 25, 20, 12 y 8 %;
   - por transición entre años, para la persistencia: 40, 30, 20 y 10 %;
   - con historias más cortas, los pesos se renormalizan.

   Busca que un año malo antiguo no haga saltar el score al entrar o salir de la ventana, sin olvidar el ciclo. Su especificación por tipo de métrica (niveles, CAGR, persistencia, dispersión, drawdown, conversión de caja, dilución) está en el tag `pre-cleanup`:
   - `data/seals/history_window_option_c_metric_weighting.json`;
   - `data/seals/history_window_methodology_decision_report.md`;
   - `data/seals/fast_scoring_v2_shadow_4_frozen_manifest.json`;
   - el script de laboratorio `src/engine/scoring/growth_dimension_methodology_lab.py`.

   Trátalo como diseño de partida, no como verdad. Las estadísticas de validación de entonces salieron de un laboratorio aparte, no del motor.
2. **El resto de lo diseñado y no aplicado.** Haz el inventario y evalúa cada pieza con el mismo criterio. Como mínimo:
   - las curvas de cuatro componentes de la decisión 1 de la auditoría 0.5;
   - la dimensión de crecimiento "V2" de shadow.4, con otros componentes, pesos y curvas;
   - los componentes con peso en la configuración que no se calculan de verdad (por ejemplo, la concentración de clientes).
   Puede haber más.
3. **Que la decisión sea fácil para el usuario.** Para cada cambio propuesto, una comparación antes/después sobre datos reales:
   - qué empresas suben o bajan, y cuánto;
   - cómo cambia el ranking;
   - qué empresas entran o salen de la selección para DEEP;
   - si el score es más estable entre fechas de corte consecutivas, que es la razón de ser de la Opción C.
   Explica cada cambio con ejemplos concretos de empresas.
4. **Lo aprobado queda aplicado y en la configuración,** como nueva versión de la política y de la estrategia. Lo descartado no deja rastro en el código ni en `config/`.
5. **Pendientes de la Fase 0.5, ya decididos por el usuario.** Aplícalos sin volver a preguntar:
   - **Emisores extranjeros:** los que presentan 20-F o 40-F (hoy ARM) no pasan a DEEP, y la salida lo dice explícitamente ("emisor extranjero, fuera de alcance") en lugar de depender de que su cobertura quede incompleta.
   - **PER en vivo de Yahoo en small:** quita de la configuración su peso (0,07), que ya no tiene efecto. Comprueba que la ordenación de small no cambia.
   - **Bolsa de Texas (TXSE):** inclúyela en `config/universe.json`. Si faltan precios de esos valores, el filtro no debe pararse.
   - **Ficheros antiguos de `data/` que nadie usa:** bórralos (lista en «Pendiente o sin verificar» de `docs/audits/fase0_5.md`).

   Ya están decididos y no forman parte de la recalibración: puedes hacerlos al principio, cada uno con su verificación y su commit.

## Criterios de éxito (los comprueba la auditoría de cierre)

- Cada cambio de metodología tiene su comparación antes/después y la aprobación explícita del usuario.
- El motor aplica exactamente lo que dice la configuración: ningún componente con peso deja de calcularse y nada se describe sin aplicarse. Lo demuestran tests con casos conocidos (por ejemplo, una empresa sintética con un año malo antiguo).
- La configuración sigue siendo la única fuente de pesos, curvas y ventanas.
- Ejecución completa online y offline a 2026-10-08 de principio a fin, con las diferencias respecto a la versión anterior explicadas. El test "incremental = completa" sigue en verde.
- Los tiempos no empeoran de forma apreciable.
- Tests en verde.

## Indicaciones específicas

- **Autonomía.** Tienes más detalle que quien escribe esto. Decide el orden, el cómo y la forma de medir la estabilidad. Lo de arriba es contexto, no una lista de pasos.
- **En esta fase casi todo es una decisión metodológica.** El usuario decide, pero quiere tu recomendación razonada. Agrupa las decisiones para no pararte por cada detalle: lo ideal es un informe comparativo con tu propuesta y una sola ronda de aprobación, como mucho dos.
- **Paradas obligatorias:** el plan inicial, la ronda de decisiones y la auditoría de cierre (`docs/audits/fase0_6.md`).
- **Mide con el motor real,** no con scripts de laboratorio. Si para medir la estabilidad necesitas ejecutar fechas de corte anteriores y faltan datos de entrada para ellas, genera lo que haga falta con `federales fetch` o dilo en el plan. Los scripts temporales de análisis van al directorio temporal de la sesión, no al repo.
- **`companyfacts.zip`:** no se archivan copias por defecto. Para comparar contra la referencia usa la copia que ya existe en `data/sec_edgar/archive/`.
- **Quedan fuera de esta fase:**
  - el coste de capital y la tasa de descuento, que se deciden con DEEP;
  - el scoring de small (Fase 4);
  - la base de datos local (Fase 0.7);
  - DEEP.
  Si encuentras algo de eso, anótalo en el informe.
- **Sin legado:** cuando la versión nueva está verificada y aprobada, la vieja se borra.

## Git

Trabaja sobre `main`. Si tu sesión está en otra rama o worktree, fusiónala en `main` al cerrar y bórrala. Haz commits locales durante la fase. El push solo se hace cuando el usuario apruebe la auditoría de cierre.

## Tu primera respuesta

Confirma en pocas líneas que has entendido el objetivo. Después revisa el motor, la configuración y los diseños antiguos del tag `pre-cleanup`, y presenta tu plan con:
- el inventario de lo diseñado y no aplicado;
- cómo vas a medir cada cambio;
- qué decisiones necesitarás.

No modifiques código hasta que el plan esté aprobado.
