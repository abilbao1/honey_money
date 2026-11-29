Vas a ejecutar la **Fase 5** de federales: completar la experiencia diaria y semanal del inversor en la aplicación web local HTML con el **Diario de inversión automático**, el **Asistente de dinero nuevo** y la **Vista 360° unificada por empresa**.

## Contexto y lectura obligatoria antes de empezar

Lee `AGENTS.md`, `docs/project/PROJECT_MEMORY.md`, `docs/project/ROADMAP.md` (Fase 5) y las auditorías de cierre de las Fases 3 y 4 (`docs/audits/fase3_cartera_watchlist.md` y `docs/audits/fase4_actualizar_calendario.md`). El autor no lee el código línea a línea: explica siempre todo en español llano y con casos reales.

Antes de proponer nada ni escribir código, **investiga a fondo el estado real del proyecto**:
- Tablas actuales de `data/federales.db` tras las Fases 3 y 4 (operaciones de Portfolio, Watchlist, instantáneas históricas, eventos SEC/insiders/noticias, calendario, análisis DEEP, revisiones diferenciales y planes técnicos).
- Contratos reales de `src/macro/` (bandas sugeridas para dinero nuevo, estado del mercado y aviso `review_watchlist`) y de `src/technical/` (`plan_status`, `max_acceptable_price`, `allow_average_down`, `allow_pyramiding`, reparto por tramos y soporte de `--position-pct`).
- Rutas, plantillas y componentes actuales en `src/ui/` (`deep_detail.html`, `technical.html`, pantallas de Portfolio, Watchlist, Novedades/Calendario y el módulo reservado `journal` en `src/ui/registry.py`).

## Objetivo de la fase

Cerrar la experiencia de usuario de la herramienta uniendo todas las piezas ya construidas en tres capacidades que convierten los datos en disciplina real de inversión:
1. **Memoria sin fricción (Diario automático):** que cada entrada, cambio de tesis y salida quede documentada casi sola desde el día 1, permitiendo evaluar decisiones meses después sin sesgo retrospectivo.
2. **Asignación disciplinada de capital (Asistente de dinero nuevo):** que, cuando el usuario aporta dinero nuevo, el sistema cruce Macro, Portfolio, Watchlist, DEEP y Técnico de forma determinista y honesta (sin inventar porcentajes óptimos de liquidez).
3. **Cero saltos entre pestañas (Vista 360° por empresa):** que al hacer clic en cualquier ticker desde cualquier pantalla de la app, el usuario tenga toda la información viva de esa empresa organizada en una sola página con pestañas internas.

## Marco y decisiones ya cerradas por el usuario

1. **Diario de inversión automático (sin pereza para rellenarlo):**
   - **Al registrar una compra:** el sistema congela automáticamente una foto del análisis DEEP activo para esa estrategia (`analysis_id`, tesis en una frase, precio de entrada, valor estimado, rentabilidad anual esperada en ese momento y lista de hitos vigentes). El usuario solo añade una nota breve si le apetece.
   - **Al registrar una venta (parcial o total):** solo exige elegir una etiqueta rápida de motivo (`tesis debilitada/rota`, `precio por encima de valor`, `mejor alternativa`, `rebalanceo por peso`, `error de análisis`, `liquidez`) + nota breve opcional.
   - **Seguimiento continuo y post-venta:**
     - Línea temporal unificada por empresa desde el día 1 (análisis inicial, entradas/ampliaciones, revisiones diferenciales «Revisar DEEP», cambios de estado de tesis y alertas 0–4, notas personales fechadas, salidas).
     - **Evaluación de posiciones cerradas:** para operaciones cerradas, mostrar rentabilidad final realizada (EUR/USD) y evolución posterior de la empresa (qué ocurrió 6–12 meses después de salir, para detectar si las salidas fueron acertadas o prematuras).
     - Resumen de lecciones por motivo de salida y por estrategia (100 % determinista, sin texto inventado).
2. **Asistente de dinero nuevo (honesto y determinista):**
   - El usuario introduce el importe que quiere asignar (en EUR o USD).
   - **Bloque superior de contexto Macro:** muestra de forma clara la situación actual (`src/macro/`), advirtiendo si el mercado está sobreextendido o si hay riesgo de caídas adicionales (`review_watchlist` activo con reparto prudente `25/37,5/37,5 %`). Deja explícito que **no se calcula un «% óptimo de liquidez» y que mantener liquidez siempre es una opción válida** cuando las oportunidades no cumplen el margen de seguridad.
   - **Cruce determinista de reglas (sin lenguaje de «comprar»):**
     - Compara el peso actual por estrategia en Portfolio frente a las bandas de Macro.
     - Identifica candidatas elegibles tanto en **Portfolio** (solo si el plan técnico/fundamental permite ampliar o piramidar: alerta de tesis < 2, precio bajo techo y reglas de `src/technical/` cumplidas) como en **Watchlist** (precio bajo `maximum_acceptable_price`, alerta < 2, plan técnico disponible).
     - Ordena las opciones que cumplen todos los criterios por **rentabilidad anual esperada ajustada al precio actual** y muestra avisos claros si asignar ese importe superaría límites de concentración individual/sectorial o añadiría peso a un grupo de alta correlación en cartera.
     - Muestra el encaje orientativo con los tramos del plan técnico (`src/technical/`) para ese importe.
3. **Vista 360° por empresa (`/company/{ticker}` o por `CIK`):**
   - Reúne en una sola vista coherente con pestañas internas toda la vida de una empresa:
     1. **Resumen y mi posición:** precio actual, rentabilidad real (si está en cartera) + rentabilidad esperada hoy, estado de tesis y alerta, estado técnico, botón «Revisar DEEP» si hay recomendación activa y acceso rápido a registrar compra/venta o nota.
     2. **DEEP (10 preguntas + historial de revisiones):** ficha narrativa, escenarios, sensibilidad, evidencia y selector para ver las diferencias de la última revisión o versiones anteriores.
     3. **Técnico y plan de entrada:** gráfico interactivo con soportes, techo DEEP, rango atractivo y tramos ajustados al peso actual real de tu posición (`--position-pct`).
     4. **Novedades, SEC e Insiders:** eventos SEC (8-K, 10-Q/10-K, 13D), Form 4 de insiders, noticias de contexto y próximas fechas del calendario de esa empresa.
     5. **Diario e Hitos:** línea temporal completa desde el día 1, semáforo de hitos cumplidos/pendientes/vencidos y notas personales.
   - **Soporte multi-estrategia:** si la empresa tiene análisis en más de una estrategia (`(CIK, estrategia)`), mostrar un selector limpio de estrategia en la cabecera (destacando cuál es la estrategia asignada a tu posición real si está en cartera).
   - Todos los enlaces a tickers desde Portada, Portfolio, Watchlist, Calendario y Novedades deben converger de forma natural hacia esta vista, evitando duplicar plantillas que mantengan la misma información en dos sitios distintos (regla «sin legado» de `AGENTS.md`).

## Qué debes investigar antes de diseñar e implementar (obligatorio)

Investiga primero el código real y detecta contradicciones o puntos de mejora antes de escribir una línea de código:
1. **Conectar peso real de Portfolio con `src/technical/`:** revisa cómo usa hoy `src/technical/planner.py` el parámetro de porcentaje de posición actual (`--position-pct`) y comprueba si al entrar desde la Vista 360° o el Asistente de dinero nuevo hay contradicciones entre las reglas de piramidación/promediación de `technical` y el estado de tesis de `deep check`.
2. **Congelación de la foto de tesis y trazabilidad histórica:** comprueba exactamente qué columnas de `analysis`, `scenario`, `narrative` y `rule` conviene referenciar o copiar al congelar una entrada en el diario, de modo que si meses después hay nuevas versiones de DEEP o cambia la configuración, la foto original de la compra permanezca 100 % fiel a lo que viste el día que invertiste.
3. **Unificación de plantillas HTML sin código duplicado:** revisa `deep_detail.html`, `technical.html` y las plantillas nuevas de Fases 3–4 para ver cómo modularizar en `templates/partials/` los bloques de DEEP, Técnico, Novedades y Diario de modo que la Vista 360° reutilice exactamente las mismas piezas sin duplicar lógica ni HTML.
4. **Criterios de ordenación y filtros del Asistente de dinero nuevo:** analiza casos borde concretos (ej. Portfolio vacío al empezar; solo una estrategia implementada hasta Fase 6; todas las empresas de Watchlist por encima de `maximum_acceptable_price`; empresa que cumple dos estrategias) y propón cómo debe comportarse cada caso de forma transparente y honesta.
5. **Revisión general de navegación en `src/ui/registry.py`:** comprueba cómo queda el menú lateral completo tras activar `journal`, añadir el Asistente de dinero nuevo y consolidar la Vista 360°, asegurando que la navegación sea intuitiva y sin redundancias.

## Forma de trabajo y paradas

Desarrollo vertical de punta a punta, tests de comportamiento focalizados (congelación de diario, cálculos del asistente de dinero nuevo, casos borde multi-estrategia, rutas HTML), toda regla configurable en `config/` y estricto respeto al aviso de no asesoramiento financiero.

### Paradas obligatorias
1. **Parada 1 — Investigación y Plan Inicial (antes de tocar código):** presenta un informe conciso en español con:
   - contradicciones o fricciones encontradas entre Portfolio, DEEP, Macro y Técnico;
   - tu propuesta de esquema SQLite (si hace falta migración para el diario y fotos congeladas), lógica del Asistente de dinero nuevo y refactorización limpia hacia la Vista 360°;
   - cualquier decisión metodológica abierta (por ejemplo, cómo ponderar desajuste frente a bandas Macro vs mayor rentabilidad esperada en el orden del asistente, o qué pasa cuando solo está activa `value_investing`).
   Para y espera aprobación.
2. **Parada 2 — Decisiones metodológicas inesperadas (solo si surgen):** consulta antes de asumir.
3. **Parada 3 — Auditoría de cierre de la Fase 5:** verifica todo el flujo de extremo a extremo sobre casos reales (compra → foto congelada → revisión → venta con motivo → evaluación post-venta → simulación de dinero nuevo → navegación completa por la Vista 360°), ejecuta la suite completa de tests y redacta la auditoría única en `docs/audits/fase5_diario_360.md` junto con un informe breve para el usuario en español sin jerga. No edites `PROJECT_MEMORY.md` ni `ROADMAP.md`.
