[← 5. Rutinas recomendadas](rutinas.md) · [Índice](guia.md) · [Siguiente: 7. Glosario y limitaciones →](glosario-y-limites.md)

# 6. Guía rápida de cada pantalla

Honey Money organiza todo el flujo en **14 pantallas** accesibles desde el menú lateral y el buscador superior (*Buscar empresa*). Cada proceso tiene un único sitio desde donde se lanza, para evitar botones duplicados.

---

## Seguimiento diario y semanal

| Pantalla | Para qué sirve | Qué puedes hacer en ella |
|---|---|---|
| **Inicio** (`/`) | Tu tablero principal de control en dos pestañas (*Resumen* y *Desde tu última revisión*). | Lanzar la **Actualización general**, ver de un vistazo tu cartera y liquidez, el escenario Macro, los últimos cortes FAST, las **tareas recomendadas**, la bandeja **Requiere tu atención** y los **próximos 15 días**. Marcar avisos como revisados u ocultarlos. |
| **Cartera** (`/portfolio`) | Registro de tus posiciones con las pestañas **Posiciones**, **Rentabilidad y análisis** y **Dinero nuevo**. | Registrar operaciones estudiadas o externas, elegir su origen de fondos, confirmar dividendos y consultar rentabilidad en EUR/USD, TWR frente al S&P 500, TIR, reparto por estrategia y sector, beta, correlaciones y coste de oportunidad. |
| **Watchlist** (`/watchlist`) | Lista de vigilancia de empresas estudiadas con FAST + DEEP que aún no tienes en cartera (o que sigues bajo otra estrategia). | Añadir empresas estudiadas, fijar un techo personal o notas, ver distancia al techo DEEP, saltar a Análisis técnico cuando estén cerca del techo, pasar a Cartera (solo si cotizan bajo techo) o archivar sin borrar historial. |
| **Dinero nuevo** (`/portfolio?tab=dinero-nuevo`) | Pestaña de Cartera para simular una aportación en EUR o USD. | Filtrar por estrategia, ver las opciones aptas ordenadas por rentabilidad estimada, consultar el tramo inmediato, la reserva para soportes, las alertas de concentración y correlación y el motivo de cada exclusión. |
| **Noticias, calendario y diario** (`/journal`) | Centro de contexto y seguimiento con las pestañas **Noticias**, **Calendario** y **Diario**. | Leer titulares relevantes agrupados por empresa, consultar resultados y dividendos en el calendario y distinguir cada hito DEEP por su estrategia. En Diario puedes añadir notas y revisar la tesis, el motivo de salida y la evolución posterior de las posiciones cerradas. |

---

## Descubrimiento y análisis profundo

| Pantalla | Para qué sirve | Qué puedes hacer en ella |
|---|---|---|
| **Macro** (`/macro`) | Clima de mercado y orientación para dinero nuevo. | Ver el nivel de alerta (0 a 3), los 6 indicadores clave, los pesos por estrategia y los gráficos históricos. La **Actualización general** de Inicio guarda el corte numérico. Con LLM activo, desde Macro puedes lanzar la lectura explicada. |
| **FAST** (`/fast`) | Filtro y puntuación cuantitativa del universo estadounidense por estrategia. | Cambiar entre *Value Investing*, *Compounders* y *Small Caps*, lanzar un nuevo corte FAST, filtrar empresas por puerta (*Automática*, *Manual*, *Bloqueada* o veto), revisar el contraste 10-K, consultar el resumen estadístico del corte y lanzar **DEEP** sobre las candidatas que elijas. |
| **DEEP** (`/deep`) | Catálogo de todos los análisis profundos realizados (vigentes o historial completo). | Ver de un vistazo las 10 preguntas en cuadrícula 5×2, riesgo de trampa/desgaste/fragilidad, valor ponderado, rentabilidad esperada e insignia de modo (`Con IA` vs `Mecánico`), reanudar análisis en curso y abrir cualquier ficha o comparador de diferencias (`/deep/{id}/diff`). |
| **Análisis técnico** (`/technical`) | Mapa de zonas de interés, soportes, tendencia y plan por tramos anclado al techo DEEP. | Seleccionar cualquier empresa con DEEP válido, calcular o recalcular su perfil técnico, consultar la lectura IA (si está activa), ver zonas de soporte/resistencia, estado del Tramo 1 (*Parcial* / *Cubierto*), permisos de promediar/piramidar e invalidación técnica. |
| **Vista 360°** (`/company/{ticker}`) | Ficha completa de una empresa accesible desde el buscador superior o cualquier enlace de ticker, con selector de estrategia si tiene más de una. | Recorrer sus **6 pestañas** sin saltar entre pantallas: **1. Resumen**, **2. DEEP (10 preguntas)**, **3. Seguimiento** (en 3 bloques: criterios de salida de la estrategia, invalidaciones/hitos DEEP y evolución FAST), **4. Técnico**, **5. Novedades y SEC** y **6. Diario** (con notas y línea temporal gráfica desde el día 1). Editar tu peso objetivo y lanzar **Revisar DEEP** cuando corresponda. |

---

## Control, verificación y ajustes

| Pantalla | Para qué sirve | Qué puedes hacer en ella |
|---|---|---|
| **Registro del motor** (`/track-record`) | Verificación transparente del sistema en 3 pestañas (*Resumen histórico*, *Metodología y sesgos* y *Seguimiento real*). | Explorar la simulación histórica 2012–2026 frente al S&P 500 y otros índices (filtrando por estrategia, umbral `≥ 80/85/90` y escalón `E1/E2/E3`), revisar limitaciones metodológicas y seguir los resultados reales hacia adelante junto con la calibración de proyecciones DEEP (que se irá poblando conforme cierren ejercicios anuales desde septiembre de 2027). |
| **Ajustes** (`/settings`) | Preferencias personales y mantenimiento de datos en 2 pestañas (*Tus ajustes* y *Calidad de datos SEC*). | Elegir modo con IA o mecánico y asistente (Codex, Antigravity, Claude Code), ajustar tu liquidez declarada, reparto base de estrategias, comisión por defecto, tramos habituales/prudentes y activación automática en Tensión; descargar o restaurar copias de seguridad `.db`; y revisar propuestas de calidad de datos SEC. |
| **Centro de tareas** (`/jobs`) | Visor de tareas en segundo plano (sin duplicar lanzadores). | Seguir en directo el avance y la consola de cualquier tarea en curso (FAST, DEEP, Macro, Técnico, Actualización general), cancelar una ejecución limpiamente y abrir el resultado en cuanto termine. |

---

[← 5. Rutinas recomendadas](rutinas.md) · [Índice](guia.md) · [Siguiente: 7. Glosario y limitaciones →](glosario-y-limites.md)
