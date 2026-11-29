Vas a ejecutar la **Fase 3** de federales: cerrar la puerta de paso de FAST a DEEP y construir el núcleo de seguimiento en la aplicación web local HTML (**Portfolio, Watchlist, Actualización rápida y Portada limpia**).

## Contexto y lectura obligatoria antes de empezar

Lee `AGENTS.md`, `docs/project/PROJECT_MEMORY.md` y `docs/project/ROADMAP.md` (Fase 3). El autor no lee el código línea a línea: explica siempre las decisiones, pruebas y resultados en español llano y con ejemplos concretos de empresas reales del repositorio.

Antes de proponer nada ni escribir código, **investiga a fondo el estado real del proyecto**:
- Esquema actual de `data/federales.db` y migraciones en `src/db.py` (tablas `company`, `fast_run`, `deep_selection`, `analysis`, `scenario`, `projection`, `rule`, `review`, `technical_plan`).
- Cómo funciona hoy la selección FAST → DEEP en `src/scoring/` y `config/strategies/*.json` (en `value_investing.json` hoy existe `min_quality`, `quality_exponent`, `max_companies`, `retention_rank`; comprueba qué ocurre con las empresas retenidas por contraste 10-K o cobertura).
- Cómo calcula `src/deep/valuation.py` y `src/deep/tracking.py` la rentabilidad anual implícita y el valor ponderado a partir de los flujos guardados, para poder recalcular la **rentabilidad esperada ajustada al precio de hoy** en Python sin gastar tokens LLM.
- Cómo descarga y cachea precios y series diarias `src/technical/fetch.py` (Twelve Data + Yahoo Finance) y cómo calcula beta y retornos frente a `SPY`.
- Cómo está montada la interfaz HTML local en `src/ui/` (`app.py`, `data.py`, `jobs.py`, `registry.py`, `templates/dashboard.html`, `templates/fast.html` y librerías locales en `src/ui/static/vendor/`).

## Objetivo de la fase

Entregar un flujo completo de punta a punta (**datos/SQLite → motor Python determinista → subcomando CLI → pantallas HTML**) que permita al usuario:
1. Controlar exactamente qué empresas pasan de FAST a DEEP sin desperdiciar tokens.
2. Mantener su **Watchlist** y su **Portfolio** de acciones estadounidenses con histórico desde el día 1.
3. Pulsar un botón **«Actualizar» (rápido, sin LLM)** y ver en segundos la foto real de su cartera combinando **pasado** (rentabilidad real EUR/USD vs S&P 500) y **futuro** (rentabilidad esperada hoy con DEEP), junto a sus riesgos de concentración, beta y correlación.
4. Abrir una **Portada (`/`)** limpia y respirable, pensada para una revisión semanal en calma y diaria en picos de VIX/caídas.

## Marco y decisiones ya cerradas por el usuario

1. **Puerta FAST → DEEP (gobernada por `config/strategies/<id>.json`):**
   - `combined ≥ 90`: pasa automáticamente a DEEP (con un tope de seguridad configurable por si tras una caída generalizada aparecieran demasiadas empresas a la vez).
   - `80 ≤ combined < 90`: zona elegible manualmente por el usuario desde la pantalla de FAST (botón para enviar a DEEP).
   - `combined < 80`: bloqueada para DEEP nuevo (las preguntas de DEEP asumen encaje con la estrategia).
   - Se mantienen siempre las garantías de seguridad vigentes (`min_quality`, cobertura `HIGH` y contraste 10-K limpio).
   - **Excepción obligatoria:** una empresa que ya esté en Portfolio o Watchlist nunca queda bloqueada para «Revisar DEEP», aunque su score actual caiga por debajo de 80 (por ejemplo, al encarecerse).
2. **Múltiples estrategias por empresa:**
   - En FAST, DEEP y Watchlist, la unidad de análisis es **`(CIK, estrategia)`** (una empresa puede salir en dos estrategias con análisis distintos).
   - En Portfolio (dinero real), cada posición tiene **una única estrategia asignada al entrar** (para evitar doble conteo y cambios silenciosos de tesis).
3. **Alcance y entrada de operaciones:**
   - Solo empresas estadounidenses (cubiertas por SEC EDGAR). Sin importación de CSV externos por ahora.
   - Formulario mínimo sin fricción: el usuario solo teclea `Ticker`, `Tipo` (Compra/Venta), `Fecha` (por defecto hoy), `Nº acciones` y `Precio USD`. El sistema autorrellena `Estrategia` (desde DEEP si existe), tipo de cambio `EUR/USD` de esa fecha y `Comisión = 0` (editables si el usuario quiere).
   - Soportar **splits** (para que los precios ajustados no rompan la rentabilidad histórica) y **dividendos** (con propuesta automática a partir de fechas ex-dividendo para confirmar en 1 clic o entrada manual).
   - Permitir registrar una posición heredada sin DEEP todavía, marcándola claramente como `Sin tesis DEEP` (cuenta en rentabilidad histórica, reparto, beta y correlación, pero queda fuera de la rentabilidad esperada media de cartera hasta analizarse).
4. **Histórico desde el día 1 y sin borrado:**
   - Guardar instantáneas periódicas (`fecha`, `precio`, `rentabilidad esperada`, `estado de tesis`, `alerta`) mientras la empresa esté en Portfolio o Watchlist.
   - Nada se borra al cerrar una posición o salir de Watchlist: pasa a estado `cerrada`/`archivada`.
5. **Métricas de Portfolio y Watchlist:**
   - **Pasado:** rentabilidad real en **EUR y USD** (separando efecto empresa, dividendos y divisa), **TWR** frente al S&P 500 y **MWR/TIR**.
   - **Futuro:** **rentabilidad anual esperada (ponderada) al precio de hoy** recalculada en Python desde los flujos DCF vigentes + distancia al `maximum_acceptable_price` y estado de tesis (`deep check` 0–4).
   - **Estructura y riesgos ocultos:** reparto por estrategia (comparado con las bandas de `src/macro/`), por sector/industria (FF12/FF48), peso por empresa con alertas de concentración, **beta ponderada de la cartera frente a `SPY`** y **alertas de alta correlación** entre posiciones.
   - **Gráfico de Coste de Oportunidad (ECharts):** Portfolio y Watchlist en el mismo gráfico de dispersión (rentabilidad esperada hoy frente a riesgo/calidad, tamaño por peso en cartera).
6. **Portada minimalista (`/`):**
   - Sustituir la densidad actual de `dashboard.html` por 4 bloques limpios: (1) botón principal `Actualizar` + franja fina de Macro en una línea; (2) bandeja `Requiere tu atención` (por ahora alertas de precio Watchlist, techo superado, alertas `deep check ≥ 2` y aviso `review_watchlist`; en la Fase 4 se sumarán los disparadores SEC/Insiders); (3) pulso compacto del Portfolio (valor, rentabilidad vs S&P 500, rentabilidad esperada media); (4) bloque reservado/sencillo de próximos 15 días (que la Fase 4 llenará con el calendario completo).
   - **Fuera de alcance en esta fase:** control fiscal español (FIFO/2 meses), copia de seguridad en 1 clic, disparadores SEC/Insiders/Noticias (Fase 4), Diario completo y Vista 360° (Fase 5).

## Qué debes investigar antes de diseñar e implementar (obligatorio)

No implementes nada antes de completar esta investigación y detectar posibles contradicciones en el código existente:
1. **Revisa `src/db.py` y `src/deep/` para el par `(CIK, estrategia)`:** comprueba si `analysis`, `review` o `technical_plan` asumen hoy que solo existe una estrategia por `CIK` (por ejemplo, `UNIQUE (cik, cutoff)` en `technical_plan` o consultas que toman «el último análisis del CIK» sin filtrar por estrategia). Propón cómo resolverlo limpiamente sin romper datos existentes.
2. **Comprueba la coherencia entre `selection` actual (`max_companies: 15`, `retention_rank: 5`) y los nuevos umbrales `90 / 80–90`:** verifica con el último corte real de `value_investing` cómo interactúan el contraste 10-K, `min_quality`, `combined ≥ 90` y la zona manual `80–90`, y qué ocurre con el flujo de `federales deep` cuando el usuario envía manualmente una empresa del rango `80–90`.
3. **Revisa cómo recalcular la rentabilidad esperada al precio de hoy sin tocar ni duplicar fórmulas de DEEP:** localiza la función exacta en `src/deep/valuation.py` y comprueba si los datos guardados en SQLite (`projection`, `scenario`, `result`) bastan para recalcularla al céntimo cuando cambia el precio, o si falta algún campo (p. ej. caja neta o acciones diluidas).
4. **Revisa fuentes gratuitas y caché para EUR/USD, precios en lote, splits y dividendos:** comprueba qué ya usa `src/technical/fetch.py` o `src/fetch/` para evitar añadir dependencias innecesarias y respetar límites de API.
5. **Revisa cómo integrar `federales update --fast` en el centro de tareas (`src/ui/jobs.py`):** asegura que pulsar «Actualizar» desde la portada no bloquee la interfaz y refresque las vistas con HTMX.

## Forma de trabajo y paradas

Trabaja con **desarrollo vertical** (cada bloque debe quedar probado de punta a punta antes de pasar al siguiente, con tests focalizados y sin dejar código muerto ni capas «por si acaso»). Recuerda los principios de `AGENTS.md`: parámetros económicos en `config/`, cálculos deterministas en Python, cero lenguaje de asesoramiento financiero («cumple tus criterios», «rango de valor estimado», nunca «comprar/vender»).

### Paradas obligatorias
1. **Parada 1 — Investigación y Plan Inicial (antes de tocar código):** presenta un informe breve en español con:
   - qué contradicciones o huecos técnicos has encontrado en el repositorio actual;
   - tu propuesta concreta de esquema SQLite (nueva migración), configuración, arquitectura de módulos (`src/portfolio/` o similar) y diseño de las pantallas;
   - cualquier decisión metodológica abierta (por ejemplo: umbrales por defecto de concentración individual/sectorial o de alerta de correlación, tope máximo de automáticos `≥ 90`) para que el usuario decida.
   Para y espera aprobación.
2. **Parada 2 — Decisiones metodológicas inesperadas (solo si surgen durante el desarrollo):** si encuentras una ambigüedad de método no resuelta, pregúntala antes de asumirla.
3. **Parada 3 — Auditoría de cierre de la Fase 3:** una vez implementado y verificado todo (tests de comportamiento + pruebas con casos conocidos de TWR/MWR/divisa/splits + ejecución real sobre los datos del repo + revisión visual de la app web), ejecuta la suite completa de tests y redacta el documento único de auditoría en `docs/audits/fase3_cartera_watchlist.md`, junto con un informe breve para el usuario en español sin jerga. No modifiques `PROJECT_MEMORY.md` ni `ROADMAP.md` (propón los ajustes en tu informe para la sesión central).
