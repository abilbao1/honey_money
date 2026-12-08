# Honey Money

![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B%20(probado%20en%203.14)-166534?style=flat-square)
[![Licencia MIT](https://img.shields.io/badge/Licencia-MIT-a66a0f?style=flat-square)](LICENSE)
[![Tests CI](https://github.com/abilbao1/honey_money/actions/workflows/tests.yml/badge.svg)](https://github.com/abilbao1/honey_money/actions/workflows/tests.yml)

**Aplicación web local y gratuita para analizar empresas de Estados Unidos con datos de SEC EDGAR, estimar su valor (DCF) y seguir tu cartera.**
Todo funciona sobre una base de datos SQLite en tu equipo, sin servidores externos, sin APIs de pago y con estrategias gobernadas por ficheros de configuración.

---

## Cómo se ve por dentro (Modo Demo)

Las siguientes capturas están generadas directamente con `honey_money demo` sobre cuatro empresas 100 % ficticias:

| Portada | Cartera |
|---|---|
| ![Portada de Honey Money en modo demo](docs/images/demo_portada.png) | ![Cartera y reparto de capital en modo demo](docs/images/demo_cartera.png) |

**Vista 360° por empresa · Valoración DEEP (escenarios, sensibilidad y proyección a 5 años):**

![Vista 360 grados con valoración DEEP en modo demo](docs/images/demo_vista360_deep.png)

---

## El flujo completo

Honey Money organiza el trabajo por etapas: cada paso reduce la lista de empresas y guarda el estado en tu base SQLite.

```text
Macro (clima de mercado)
  └──► FAST (búsqueda y filtro contable + nota de Calidad y Precio sobre todo EE. UU.)
         └──► DEEP (análisis en profundidad: 10 preguntas, señales y escenarios DCF en Python)
                └──► Técnico (plan de entrada por tramos bajo el techo DEEP)
                       └──► Watchlist / Cartera / Diario
                              └──► Seguimiento, alertas SEC/Insiders y Calendario
```

- **Números en Python, criterio en el LLM:** todo cálculo (ratios, puntuación FAST, DCF, DCF inverso, probabilidades, indicadores técnicos, TWR/TIR) es Python determinista. Cuando activas un asistente LLM, este lee informes SEC con citas literales verificadas y propone supuestos, nunca inventa cifras finales.
- **Tres estrategias listas para usar:** *Value Investing*, *Compounders* y *Small Caps* (calibradas sobre simulación histórica 2012–2026) y diseño abierto para crear estrategias propias.
- **Modo mecánico o con LLM:** funciona de punta a punta sin LLM (modo mecánico en Python) o conectado al asistente de tu suscripción (**Codex**, **Antigravity** o **Claude Code**) sin pagar APIs aparte.

---

## Inicio rápido

Requiere **Python 3.12 o superior** (el entorno fijado en `requirements.txt` está probado en **Python 3.14**).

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

Se creará una base SQLite temporal con **cuatro empresas ficticias** (`ALDR`, `VLTR`, `KSTR` y `BORL`), se abrirá tu navegador en `http://127.0.0.1:8000` con el aviso de **MODO DEMO** y podrás recorrer Macro, FAST, DEEP, Técnico, Cartera, Seguimiento, Calendario, Novedades y Diario al instante. Tu base de datos real (si ya existe) nunca se toca y el directorio temporal se limpia al cerrar.

### 2. Usarlo con tus propios datos

1. Copia `.env.example` como `.env` y rellena `SEC_USER_AGENT` con tu nombre y correo electrónico (es el identificador gratuito que exige la SEC para descargar informes; no requiere registro ni contraseña):
   ```dotenv
   SEC_USER_AGENT=Tu Nombre tu-correo@ejemplo.com
   ```
2. Ejecuta tu primer cribado FAST (la primera descarga de datos contables de la SEC tarda unos minutos; las siguientes son incrementales):
   ```bash
   honey_money run --strategy value-investing
   ```
3. Abre la aplicación web:
   ```bash
   honey_money ui
   ```
   Desde **Ajustes** puedes elegir entre **Modo mecánico (sin LLM)** o conectar tu asistente por suscripción (**Codex**, **Antigravity** o **Claude Code**).

---

## Servicios externos, claves gratuitas y modos de LLM

Honey Money no requiere ningún servicio de pago. Todas las claves opcionales se configuran en `.env` (nunca se suben a git).

| Servicio / integración | Requisito | Para qué sirve | Si no lo configuras |
|---|---|---|---|
| **Modo Demo** (`honey_money demo`) | **Ninguno** (sin red) | Explorar toda la app con 4 empresas ficticias | — |
| **Yahoo Finance** y **FRED** | **Sin clave** | Precios históricos, EUR/USD, dividendos/splits y tipos/crédito Macro | Funciona de serie |
| **SEC EDGAR** | `SEC_USER_AGENT` *(gratis, sin registro)* | Fundamentales XBRL (`companyfacts`), 10-K, 10-Q, 8-K, Form 4 y 13D | Necesario para `fetch`, `run`, `deep` y seguimiento real |
| **Finnhub** | `FINNHUB_API_KEY` *(plan gratuito opcional)* | Noticias de contexto y fechas confirmadas de resultados | Se omiten noticias; resultados estimados por Yahoo / cadencia SEC |
| **Twelve Data** | `TWELVE_DATA_API_KEY` *(plan gratuito opcional)* | Histórico diario OHLCV para Análisis técnico | Respaldo automático con Yahoo Finance |
| **Massive** *(antes Polygon.io)* | `MASSIVE_API_KEY` *(plan gratuito opcional)* | Acelera el cierre diario de todo el mercado EE. UU. en 1 petición/sesión | Respaldo automático con caché incremental de Yahoo Finance |
| **Modo mecánico (sin LLM)** | **Ninguno** (opción en Ajustes) | Escenarios DEEP por tasas base y seguimiento numérico en Python | Marcado como «fiabilidad baja»; sin lectura cualitativa de informes |
| **Asistente LLM por suscripción** | **Codex**, **Antigravity** o **Claude Code** instalados | Lectura documental de 10-K/10-Q/8-K, tesis/antítesis y notas en español llano | La app deja las peticiones en una cola local y limpia variables de API para no consumir tokens de pago |

---

## Guías y documentación

Para mantener este README ágil, el detalle está separado en guías cortas en español:

- **[Guía de uso diario y semanal](docs/guia_usuario.md)** — ritual semanal, días de volatilidad alta, recorrido de una empresa y flujo «Revisar DEEP» (enlazado a los 7 capítulos de [`docs/usuario/`](docs/index.md)).
- **[Las tres estrategias](docs/estrategias.md)** — cómo funcionan *Value Investing*, *Compounders* y *Small Caps*, y cómo ajustar parámetros en `config/` sin tocar Python.
- **[Cómo diseñar una nueva estrategia](docs/crear_estrategia.md)** — explicación sencilla sobre qué hace falta para investigar y añadir tus propios criterios de selección y salida.
- **[Preguntas frecuentes (FAQ)](docs/faq.md)** — por qué solo EE. UU., tiempos del primer `fetch`, uso sin LLM, límites gratuitos y dónde viven tus datos.

Si prefieres leer la guía como web con buscador, instala el extra opcional `pip install -e ".[docs]"`, ejecuta `python -m mkdocs serve` y abre `http://127.0.0.1:8000` (si la aplicación ya usa ese puerto, añade `-a 127.0.0.1:8001`).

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
  screening/      Filtro preliminar (higiene y mandato económico)
  scoring/        Puntuación FAST (calidad, valoración, selección y contraste 10-K)
  deep/           Análisis profundo DEEP, valoración DCF en Python y cola LLM
  macro/          Clima de mercado y bandas de reparto
  technical/      Perfil técnico y plan de entrada acotado por techo DEEP
  portfolio/      Cartera, Watchlist, TWR/TIR, Diario y Asistente de dinero nuevo
  monitoring/     Disparadores SEC/Insiders, noticias de contexto y Calendario
  study/          Laboratorio histórico sin sesgo de supervivencia y Registro del motor
  ui/             Interfaz web (FastAPI + Jinja2 + HTMX + Tabler + ECharts)
config/           Estrategias FAST/DEEP, prompts y parámetros económicos
docs/             Guías de usuario, estrategias, FAQ e imágenes
tests/            Suite de pruebas de comportamiento
```

---

## Aviso importante

> **Honey Money no es un bróker ni ofrece asesoramiento financiero.**
> La herramienta aplica de forma transparente los criterios configurados por el usuario, muestra qué empresas cumplen dichos criterios y calcula rangos estimados de valor a partir de supuestos explícitos que pueden no cumplirse. Toda decisión de inversión es exclusivamente tuya y conlleva riesgo de pérdida de capital.
