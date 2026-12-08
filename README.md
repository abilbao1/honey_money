# Honey Money

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B%20(probado%20en%203.14)-166534?style=flat-square)
[![Licencia MIT](https://img.shields.io/badge/Licencia-MIT-a66a0f?style=flat-square)](LICENSE)
[![Tests CI](https://github.com/abilbao1/honey_money/actions/workflows/tests.yml/badge.svg)](https://github.com/abilbao1/honey_money/actions/workflows/tests.yml)

**Aplicación web local y gratuita para gestionar tus inversiones en empresas de Estados Unidos desde tu ordenador:** búsqueda y filtrado contable con datos oficiales de **SEC EDGAR**, análisis en profundidad con escenarios de valoración, seguimiento de cartera (sin bróker) y diario de inversión.

> **Qué es y qué no es:** Honey Money es una herramienta de análisis y registro personal que corre 100 % en local sobre una base de datos SQLite en tu equipo. **No es un bróker, no maneja dinero, no ejecuta órdenes, no se conecta a tus cuentas bancarias y no ofrece asesoramiento financiero.** Tú operas en tu bróker habitual y llevas aquí tus estudios y seguimiento.

---

## Cómo se ve por dentro (Modo Demo)

Las siguientes capturas están generadas directamente con `honey_money demo` sobre cuatro empresas 100 % ficticias:

| Portada | Cartera |
|---|---|
| ![Portada de Honey Money en modo demo](docs/images/demo_portada.png) | ![Cartera y reparto de capital en modo demo](docs/images/demo_cartera.png) |

**Vista 360° por empresa · Análisis en profundidad y valoración (escenarios, sensibilidad y proyección a 5 años):**

![Vista 360 grados con valoración en profundidad en modo demo](docs/images/demo_vista360_deep.png)

---

## Cómo funciona (paso a paso)

Honey Money organiza tu trabajo de inversión en seis pasos ordenados, guardando todo el historial en tu base SQLite local:

```text
1. Clima de mercado (Macro)
     └──► 2. Búsqueda y filtrado inicial (FAST: filtro contable + nota de Calidad y Precio)
            └──► 3. Análisis en profundidad (DEEP: 10 preguntas, riesgos y valoración DCF en Python)
                   └──► 4. Plan de entrada (Técnico: zonas de interés bajo el precio máximo estimado)
                          └──► 5. Lista de vigilancia, Cartera (sin bróker) y Diario de inversión
                                 └──► 6. Seguimiento automático (informes SEC, insiders, resultados y Calendario)
```

- **Búsqueda inicial (`FAST`) y análisis en profundidad (`DEEP`):** en la aplicación verás estos dos nombres cortos para separar las dos fases de estudio: primero el cribado rápido sobre todas las cotizadas de EE. UU. (`FAST`) y, solo sobre las pocas candidatas que superan tus criterios, el estudio detallado de informes y valoración (`DEEP`).
- **Números en Python, criterio en el LLM:** todo cálculo (ratios, notas de calidad y precio, descuento de flujos DCF, DCF inverso, probabilidades, indicadores técnicos, TWR/TIR) es Python determinista. Si activas un asistente LLM, este lee los informes oficiales de la SEC con citas verificadas y propone supuestos, nunca inventa las cifras finales.
- **Tres estrategias listas para usar:** *Value Investing*, *Compounders* y *Small Caps* (calibradas sobre simulación histórica 2012–2026) y arquitectura abierta para probar tus propios criterios en configuración.
- **Con o sin LLM, y sin APIs de pago:** funciona íntegramente sin inteligencia artificial (**modo mecánico** en Python) o conectado en local al asistente de tu propia suscripción (**Codex**, **Antigravity** o **Claude Code**).

---

## Inicio rápido

Requiere **Python 3.11 o superior** (el entorno fijado en `requirements.txt` está probado en **Python 3.14**).

### 1. Probar la demo en 30 segundos (sin red ni claves)

```bash
git clone https://github.com/abilbao1/honey_money.git
cd honey_money
python -m venv .venv
.venv\Scripts\activate          # Windows (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
pip install -e . --no-deps

honey_money demo
```

Se creará una base SQLite temporal con **cuatro empresas ficticias** (`ALDR`, `VLTR`, `KSTR` y `BORL`), se abrirá tu navegador en `http://127.0.0.1:8000` con el aviso de **MODO DEMO** y podrás recorrer todas las pantallas (Macro, búsqueda inicial FAST, análisis en profundidad DEEP, Técnico, Cartera, Seguimiento, Calendario, Novedades y Diario) al instante. Tu base de datos real (si ya existe) nunca se toca y el directorio temporal se limpia al cerrar.

### 2. Usarlo con tus propios datos

1. Copia `.env.example` como `.env` y rellena `SEC_USER_AGENT` con tu nombre y correo electrónico (es el identificador gratuito que pide la SEC para descargar informes; no requiere registro ni contraseña):
   ```dotenv
   SEC_USER_AGENT=Tu Nombre tu-correo@ejemplo.com
   ```
2. Ejecuta tu primera búsqueda y filtrado inicial (la primera descarga de datos contables de la SEC tarda unos minutos; las siguientes son incrementales):
   ```bash
   honey_money run --strategy value-investing
   ```
3. Abre la aplicación web local:
   ```bash
   honey_money ui
   ```
   Desde **Ajustes** puedes elegir entre **Modo mecánico (sin LLM)** o conectar tu asistente por suscripción (**Codex**, **Antigravity** o **Claude Code**).

---

## Servicios externos, claves gratuitas y modos de LLM

Honey Money no requiere ningún servicio de pago. Todas las claves opcionales se guardan en `.env` (excluido de git).

| Servicio / integración | Requisito | Para qué sirve | Si no lo configuras |
|---|---|---|---|
| **Modo Demo** (`honey_money demo`) | **Ninguno** (sin red) | Explorar toda la app con 4 empresas ficticias | — |
| **Yahoo Finance** y **FRED** | **Sin clave** | Precios históricos, EUR/USD, dividendos/splits y tipos/crédito Macro | Funciona de serie |
| **SEC EDGAR** | `SEC_USER_AGENT` *(gratis, sin registro)* | Datos contables XBRL (`companyfacts`), 10-K, 10-Q, 8-K, Form 4 y 13D | Necesario para `fetch`, `run`, `deep` y seguimiento real |
| **Finnhub** | `FINNHUB_API_KEY` *(plan gratuito opcional)* | Noticias de contexto y fechas confirmadas de resultados | Se omiten noticias; resultados estimados por Yahoo / cadencia SEC |
| **Twelve Data** | `TWELVE_DATA_API_KEY` *(plan gratuito opcional)* | Histórico diario OHLCV para Análisis técnico | Respaldo automático con Yahoo Finance |
| **Massive** *(antes Polygon.io)* | `MASSIVE_API_KEY` *(plan gratuito opcional)* | Acelera el cierre diario de todo el mercado EE. UU. en 1 petición/sesión | Respaldo automático con caché incremental de Yahoo Finance |
| **Modo mecánico (sin LLM)** | **Ninguno** (opción en Ajustes) | Valoración por tasas base y seguimiento numérico en Python | Marcado como «fiabilidad baja»; sin lectura cualitativa de informes |
| **Asistente LLM por suscripción** | **Codex**, **Antigravity** o **Claude Code** instalados | Lectura documental de 10-K/10-Q/8-K, tesis/antítesis y notas en español llano | La app usa una cola local + skill `deep-llm` y limpia variables de API para no consumir tokens de pago |

---

## Guías y documentación

Para mantener este README ágil, el detalle está separado en guías cortas en español:

- **[Guía de uso diario y semanal](docs/guia_usuario.md)** — ritual semanal, días de volatilidad alta, recorrido completo de una empresa y revisión de tesis (enlazada a los 7 capítulos de [`docs/usuario/`](docs/usuario/guia.md)).
- **[Las tres estrategias](docs/estrategias.md)** — cómo funcionan *Value Investing*, *Compounders* y *Small Caps*, y cómo ajustar parámetros en `config/` sin tocar Python.
- **[Cómo diseñar una nueva estrategia](docs/crear_estrategia.md)** — explicación sencilla, sin tecnicismos innecesarios, sobre qué hace falta para investigar y añadir tus propios criterios de selección y salida.
- **[Preguntas frecuentes (FAQ)](docs/faq.md)** — por qué solo EE. UU., tiempos de la primera descarga, uso sin LLM, límites gratuitos y dónde viven tus datos.

---

## Tests y estructura del repositorio

Para ejecutar la batería de pruebas sin conexión a internet ni datos locales:

```bash
pytest -m "not local_data"
```

```text
src/
  cli.py          Comando único `honey_money` (run, deep, macro, technical, update, ui, demo, study...)
  demo.py         Generador del Modo Demo aislado en SQLite temporal
  db.py           Esquema SQLite y migraciones locales (`data/federales.db`)
  fetch/          Descargas SEC EDGAR, precios, splits y suplementos XBRL
  financials/     Extracción unificada y catálogo común de métricas
  screening/      Filtro inicial (higiene y mandato económico)
  scoring/        Puntuación inicial FAST (calidad, valoración, selección y contraste 10-K)
  deep/           Análisis en profundidad DEEP, valoración DCF en Python y cola LLM
  macro/          Clima de mercado y bandas de reparto
  technical/      Perfil técnico y plan de entrada acotado por precio máximo estimado
  portfolio/      Cartera (sin bróker), Watchlist, TWR/TIR, Diario y Asistente de dinero nuevo
  monitoring/     Disparadores SEC/Insiders, noticias de contexto y Calendario
  study/          Laboratorio histórico sin sesgo de supervivencia y Registro del motor
  ui/             Aplicación web local (FastAPI + Jinja2 + HTMX + Tabler + ECharts)
config/           Estrategias, prompts y parámetros económicos
docs/             Guías de usuario, estrategias, FAQ e imágenes
tests/            Suite de pruebas de comportamiento
```

---

## Aviso legal

> **Honey Money no es un bróker ni ofrece asesoramiento financiero o recomendaciones personalizadas de inversión.**
> La aplicación aplica de forma transparente los criterios configurados por el usuario, señala qué empresas cumplen dichos criterios y calcula rangos estimados de valor a partir de supuestos explícitos que pueden no cumplirse. Toda decisión de inversión es exclusivamente tuya y conlleva riesgo de pérdida de capital.
