Vas a ejecutar la **Fase 4** de federales: dotar al botón **«Actualizar»** de detección objetiva de novedades materiales (SEC, insiders, resultados y precio), implementar el flujo diferencial **«Revisar DEEP»** sin sesgo de anclaje, integrar noticias como contexto y construir el **Calendario unificado** de eventos clave.

## Contexto y lectura obligatoria antes de empezar

Lee `AGENTS.md`, `docs/project/PROJECT_MEMORY.md`, `docs/project/ROADMAP.md` (Fase 4) y la auditoría de cierre de la Fase 3 (`docs/audits/fase3_cartera_watchlist.md`). El autor no lee el código línea a línea: explica decisiones, contradicciones y resultados en español llano y con ejemplos de empresas reales.

Antes de diseñar ni escribir código, **investiga a fondo el estado real del proyecto**:
- Cómo funciona `federales update --fast`, las tablas de Portfolio/Watchlist/instantáneas y la bandeja «Requiere tu atención» de la Portada entregados en la Fase 3.
- Cómo implementa hoy `src/deep/tracking.py` el seguimiento en dos capas (`federales deep check`), los niveles de alerta (0–4), los hitos (`rule`, `rule_check`) y la tabla `review`.
- Qué ya extraen y cachean `src/deep/collect.py` (índice de filings SEC, 10-K/10-Q/8-K), `src/deep/insiders.py` (Form 4 con compras `code P`, ventas discrecionales `code S` fuera de plan `10b5-1`, y 13D) y `src/deep/news.py` (Finnhub con caché y control de rate-limit).
- Cómo gestiona `src/deep/run.py` y la skill `.agents/skills/deep-llm/SKILL.md` la cola de peticiones LLM y cómo asegura `analysis.inputs_key` que un análisis terminado nunca se sobrescribe.
- Qué librerías frontend locales están en `src/ui/static/vendor/` y cómo está estructurada la ruta planificada `/upcoming/news` en `src/ui/registry.py`.

## Objetivo de la fase

Entregar un sistema de seguimiento de punta a punta (**fuentes gratuitas → motor determinista de disparadores → flujo «Revisar DEEP» diferencial → CLI `federales update` → bandeja de novedades y Calendario HTML**) que resuelva dos problemas clave del inversor:
1. **No perderse nada importante** en sus empresas de Portfolio y Watchlist (nuevos resultados, eventos corporativos graves, movimientos relevantes de insiders, caídas anómalas o fechas próximas).
2. **Evitar los sesgos del LLM al actualizar una tesis:** nunca reescribir una tesis «a trozos» leyendo el informe viejo y una noticia suelta; detectar el cambio en Python con reglas objetivas y, cuando corresponda, **rehacer DEEP a ciegas y mostrar al usuario solo qué ha cambiado frente a la versión anterior**.

## Marco y decisiones ya cerradas por el usuario

1. **Disparadores objetivos que recomiendan «Revisar DEEP» (100 % deterministas en Python, umbrales en `config/`):**
   Al ejecutar `federales update` sobre las empresas activas de Portfolio y Watchlist, el motor detecta y registra eventos verificables, y recomienda lanzar **«Revisar DEEP»** si se cumple alguno de estos criterios:
   - **Resultados:** publicación de un nuevo `10-K`, o acumulación de **2 nuevos `10-Q`** desde el último DEEP.
   - **Desviación en trimestre (`10-Q`):** la capa determinista en Python de `deep check` eleva la alerta a **nivel ≥ 2**, incumple una regla de invalidación o un hito vencido, o sitúa la trayectoria real en el camino bajista.
   - **Evento corporativo material en SEC (`8-K` críticos o `13D`):** solo los ítems materiales de 8-K —cambio de dirección/auditor (`5.02`, `4.01`), adquisición o desinversión significativa (`2.01`), problema de deuda (`2.04`), costes de reestructuración o deterioro (`2.05`, `2.06`), reexpresión contable (`4.02`)— o presentación de un **Schedule 13D** (activista).
   - **Anomalía fuerte de insiders (`Form 4`):** venta discrecional relevante (código `S` fuera de plan `10b5-1`) de CEO/CFO o de un porcentaje significativo de su tenencia. *(Las compras relevantes en mercado abierto `code P` también se destacan en la bandeja como señal positiva/contexto, especialmente en Watchlist).*
   - **Caída relativa fuerte frente al mercado (`SPY`):** caída relativa **≥ 20 % desde el último DEEP** o **≥ 15 % en los últimos 30 días** frente a `SPY`.
   - **Caducidad temporal:** más de **6 meses** desde el último DEEP en **Portfolio**, o más de **12 meses** en **Watchlist**.
2. **Papel de las noticias (Finnhub):**
   - Se descargan y almacenan para Portfolio y Watchlist como **contexto reciente** (agrupadas limpiamente, sin feed interminable).
   - **Por sí solas nunca disparan «Revisar DEEP» ni modifican la tesis**, para evitar el sesgo de recencia. Solo pueden acompañar a un disparador objetivo (por ejemplo, ayudando a entender por qué hubo una caída brusca de precio).
3. **Flujo «Revisar DEEP» (a ciegas + vista de diferencias):**
   - Cuando el usuario acepta una recomendación (o pulsa manualmente «Revisar DEEP»), el motor ejecuta un nuevo análisis DEEP **a ciegas** (sin pasarle el informe anterior en el prompt de análisis) usando los datos y documentos actualizados.
   - Una vez terminado, una etapa de **conciliación (Python + resumen de diferencias)** compara la versión nueva con la anterior (de la misma estrategia) y **muestra al usuario de forma directa qué ha cambiado**:
     - cambios en valoración, rentabilidad esperada y supuestos (crecimiento, margen, vida media);
     - nuevas señales críticas o fortalezas ganadas/perdidas;
     - cambios en hitos, nivel de alerta y conclusiones de las 10 preguntas.
   - El análisis anterior nunca se sobrescribe (se conserva todo el historial en SQLite).
4. **Bandeja «Requiere tu atención» y Resumen semanal:**
   - Conectar todos los eventos detectados a la bandeja de la Portada (`/`), ordenados por prioridad: *Requiere revisión* → *Contexto relevante (insiders, 8-K informativos, noticias)* → *Sin novedades* (colapsado).
   - Ofrecer una vista limpia de **«Resumen desde tu última revisión / Resumen semanal»** para el ritual de fin de semana.
5. **Calendario unificado (aprovechando software abierto):**
   - Integrar **`FullCalendar`** (open-source MIT, en local en `src/ui/static/vendor/`, coherente con el modo claro/oscuro de Tabler) para no construir un calendario desde cero.
   - Combinar 3 fuentes en una vista mensual + agenda de próximos 15/30/60 días, filtrada **solo a las empresas de Portfolio y Watchlist**:
     - Próximas fechas de resultados trimestrales (Finnhub `/calendar/earnings` con respaldo Yahoo/histórico SEC).
     - Fechas ex-dividendo y pago estimado.
     - Fechas límite de hitos DEEP (`rule.deadline` en SQLite).
   - Rellenar el bloque de **«Próximos 15 días»** de la Portada con los eventos reales de este calendario.

## Qué debes investigar antes de diseñar e implementar (obligatorio)

Antes de proponer arquitectura ni tocar código, investiga el repositorio y documenta cualquier contradicción o límite práctico:
1. **Límites reales de SEC EDGAR y Finnhub en actualización multi-empresa:** calcula cuántas peticiones exige `federales update` para una cartera + watchlist realista (ej. 25 empresas), comprueba qué cabeceras, cachés y tiempos de espera ya existen en `src/deep/collect.py`, `src/deep/insiders.py` y `src/deep/news.py`, y diseña una actualización incremental que solo descargue lo posterior a la última fecha revisada por empresa.
2. **Calidad real de los ítems de 8-K y Form 4 en el índice SEC:** comprueba en 3–4 empresas reales del caché (`DECK`, `ANF`, `FHI`, `META` o `ADBE`) cómo vienen codificados los `items` de 8-K en `submissions/CIK*.json` y qué tan limpia es la detección de ventas discrecionales en `src/deep/insiders.py`, para calibrar umbrales realistas (por ejemplo, importe mínimo o % de tenencia en Form 4 para evitar ruido de ventas minúsculas).
3. **Encaje de «Revisar DEEP» con la arquitectura actual de `src/deep/` y la skill `deep-llm`:** revisa cómo se gestionan `inputs_key`, las versiones previas de `analysis` para un mismo `(CIK, estrategia)` y la cola de peticiones de `deep-llm`, para que el flujo a ciegas + conciliación funcione igual tanto por API como con la skill `deep-llm`, sin duplicar código ni romper análisis previos.
4. **Cobertura gratuita real de fechas de resultados y dividendos:** prueba con 4–5 tickers reales del repo qué devuelve Finnhub `/calendar/earnings` frente a Yahoo Finance y el histórico SEC, para definir una jerarquía fiable y marcar visualmente cuándo una fecha es *confirmada* frente a *estimada*.
5. **Integración con `src/ui/` y `src/ui/registry.py`:** comprueba cómo activar el módulo `news` (Calendario y Novedades) y cómo mostrar la vista de diferencias de «Revisar DEEP» de forma clara y legible.

## Forma de trabajo y paradas

Desarrollo vertical de punta a punta, tests focalizados por comportamiento (usando fixtures y mocks de SEC/Finnhub para los tests por defecto, y pruebas marcadas o verificación real aparte), parámetros configurables en `config/` y lenguaje libre de asesoramiento financiero.

### Paradas obligatorias
1. **Parada 1 — Investigación y Plan Inicial (antes de tocar código):** presenta en español un resumen con:
   - hallazgos de tu investigación (calidad de datos SEC/Finnhub, encaje con `deep-llm`, contradicciones detectadas);
   - propuesta de migración SQLite (tabla de eventos/novedades, estado de lectura/resolución, calendario, conciliación de revisiones), fichero de configuración de disparadores y diseño del flujo «Revisar DEEP»;
   - propuesta de umbrales concretos que requieran validación del usuario (por ejemplo, umbral de venta insider relevante en Form 4).
   Para y espera aprobación.
2. **Parada 2 — Decisiones metodológicas inesperadas (solo si aparecen):** consulta antes de asumir.
3. **Parada 3 — Auditoría de cierre de la Fase 4:** verifica el flujo completo sobre empresas reales (actualización, disparo de alerta, ejecución de «Revisar DEEP» y comparación de diferencias, carga de calendario y portada), pasa la suite completa de tests y escribe la auditoría única en `docs/audits/fase4_actualizar_calendario.md` junto a un informe breve para el usuario. No edites `PROJECT_MEMORY.md` ni `ROADMAP.md`.
