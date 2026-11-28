"""Modular navigation and feature registry for the federales local web UI.

Modules are grouped by functional blocks so upcoming features (Watchlist, Portfolio,
Journal, News/Calendar, Motor Track Record) appear cleanly from day 1 and can be
activated in later phases without reorganizing the shell.
"""
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class NavModule:
    slug: str
    title: str
    short_title: str
    block: str
    url: str
    icon: str
    status: str  # "ready" | "planned"
    phase: str
    summary: str
    features: Tuple[str, ...] = ()
    connects_to: Tuple[str, ...] = ()


MODULES: Tuple[NavModule, ...] = (
    # Block 1: Overview
    NavModule(
        slug="dashboard",
        title="Panel de inicio",
        short_title="Inicio",
        block="Visión general",
        url="/",
        icon="home",
        status="ready",
        phase="Activa",
        summary="Resumen ejecutivo del clima macro, alertas de seguimiento DEEP, oportunidades técnicas y tareas en curso.",
    ),
    # Block 2: Market Context
    NavModule(
        slug="macro",
        title="Macro y clima de mercado",
        short_title="Macro",
        block="Contexto de mercado",
        url="/macro",
        icon="world",
        status="ready",
        phase="Fase 2",
        summary="Las 5 variables diarias sin retardo (tipos 10A/real, crédito HY/BBB, curva, VIX/VIX3M y SPY), orientación para dinero nuevo y aviso táctico.",
    ),
    # Block 3: Company Search & Analysis
    NavModule(
        slug="fast",
        title="FAST · Filtro y puntuación",
        short_title="FAST",
        block="Búsqueda de empresas",
        url="/fast",
        icon="filter",
        status="ready",
        phase="Fase 1",
        summary="Explorador interactivo de cortes FAST por estrategia: calidad por pilares, penalizaciones, valoración y selección para DEEP.",
    ),
    NavModule(
        slug="deep",
        title="DEEP · Análisis fundamental",
        short_title="DEEP",
        block="Búsqueda de empresas",
        url="/deep",
        icon="microscope",
        status="ready",
        phase="Fase 1",
        summary="Ranking de empresas analizadas, ficha de 10 preguntas antes de invertir, escenarios DCF, sensibilidad, evidencia citada y seguimiento.",
    ),
    NavModule(
        slug="technical",
        title="Análisis técnico y entrada",
        short_title="Técnico",
        block="Búsqueda de empresas",
        url="/technical",
        icon="chart-candle",
        status="ready",
        phase="Fase 2",
        summary="Gráficos interactivos con soportes, techo de valoración DEEP, rango atractivo, régimen de tendencia y plan de entrada por tramos.",
    ),
    # Block 4: Portfolio, Watchlist & Journal (Phase 3)
    NavModule(
        slug="watchlist",
        title="Watchlist · Lista de seguimiento",
        short_title="Watchlist",
        block="Seguimiento y cartera",
        url="/upcoming/watchlist",
        icon="eye",
        status="planned",
        phase="Fase 3",
        summary="Lista de empresas en vigilancia conectada a los rangos de valoración de DEEP, alertas de precio y picos de volatilidad (VIX / crédito).",
        features=(
            "Añadir candidatas directamente desde FAST, DEEP o de forma manual por ticker/CIK.",
            "Alertas automáticas cuando el precio entra en el rango atractivo o se acerca al precio máximo aceptable.",
            "Destacado automático cuando Macro activa el aviso táctico de revisión (VIX o salto del crédito High Yield).",
            "Actualización en un clic lanzando `federales deep check` y recalculando precios y rentabilidad implícita.",
        ),
        connects_to=("DEEP (rangos de valor y `deep check`)", "Macro (aviso `review_watchlist`)", "Técnico (estado del plan de entrada)"),
    ),
    NavModule(
        slug="portfolio",
        title="Portfolio · Cartera",
        short_title="Portfolio",
        block="Seguimiento y cartera",
        url="/upcoming/portfolio",
        icon="briefcase",
        status="planned",
        phase="Fase 3",
        summary="Seguimiento de posiciones reales en cartera con rentabilidad en EUR y USD, comparación frente a índice, dividendos y concentración.",
        features=(
            "Registro de compras, ventas, comisiones, tipo de cambio y dividendos en `data/federales.db`.",
            "Rentabilidad real (TWR / MWR) en EUR y USD comparada frente al S&P 500.",
            "Desglose visual de peso por empresa, sector, estrategia y liquidez disponible.",
            "Cruce directo con `deep check` (estado de la tesis y alerta de salida) y porcentaje de posición en Técnico.",
        ),
        connects_to=("SQLite (`data/federales.db`)", "DEEP (estado de tesis y valor ponderado)", "Técnico (`--position-pct`)"),
    ),
    NavModule(
        slug="journal",
        title="Diario de inversión",
        short_title="Diario",
        block="Seguimiento y cartera",
        url="/upcoming/journal",
        icon="book",
        status="planned",
        phase="Fase 3",
        summary="Registro vivo de cada decisión: tesis original, condiciones de invalidación, hitos con fecha límite e historial completo de revisiones.",
        features=(
            "Línea temporal unificada de cada empresa: análisis DEEP inicial, entradas/salidas y revisiones `deep check`.",
            "Notas personales fechadas para revisar meses después por qué se tomó cada decisión.",
            "Semáforo de hitos cumplidos, pendientes o vencidos y cambios en el nivel de alerta (0–4).",
        ),
        connects_to=("DEEP (tablas `analysis`, `rule` y `review`)", "Portfolio (operaciones registradas)"),
    ),
    # Block 5: Future Phases (Phases 5 & 6)
    NavModule(
        slug="news",
        title="Noticias, eventos y calendario",
        short_title="Noticias y calendario",
        block="Evolución y control",
        url="/upcoming/news",
        icon="calendar",
        status="planned",
        phase="Fase 5",
        summary="Monitorización filtrada por tesis activa (8-K, Form 4 de insiders, 13D/G, resultados trimestrales), calendario y resumen semanal.",
        features=(
            "Filtro de relevancia frente a la tesis activa (sin ruido ni feeds interminables).",
            "Calendario de publicación de resultados, fechas ex-dividendo y eventos clave detectados en documentos SEC.",
            "Resumen semanal consolidado conectado al seguimiento en dos capas (`deep check`).",
        ),
        connects_to=("SEC EDGAR (8-K, Form 4, 13D/G)", "Watchlist y Portfolio", "DEEP (`deep check`)"),
    ),
    NavModule(
        slug="track-record",
        title="Registro del motor",
        short_title="Registro del motor",
        block="Evolución y control",
        url="/upcoming/track-record",
        icon="trophy",
        status="planned",
        phase="Fase 6",
        summary="Auditoría continua sin sesgo de supervivencia: cómo se comportan las selecciones de FAST y las proyecciones de DEEP frente al mercado.",
        features=(
            "Seguimiento histórico de todas las empresas seleccionadas por cada estrategia frente al S&P 500.",
            "Calibración de supuestos de DEEP: ingresos y márgenes proyectados frente a resultados reales publicados.",
            "Comparativa histórica entre estrategias (`value_investing`, `growth` y `small_cap`).",
        ),
        connects_to=("FAST (`fast_run` y `deep_selection`)", "DEEP (`projection` y `review`)"),
    ),
)

BLOCK_ORDER: Tuple[str, ...] = (
    "Visión general",
    "Contexto de mercado",
    "Búsqueda de empresas",
    "Seguimiento y cartera",
    "Evolución y control",
)


def nav_blocks() -> List[Dict[str, object]]:
    grouped: Dict[str, List[NavModule]] = {b: [] for b in BLOCK_ORDER}
    for m in MODULES:
        grouped.setdefault(m.block, []).append(m)
    return [{"name": b, "modules": grouped[b]} for b in BLOCK_ORDER if grouped.get(b)]


def get_module(slug: str) -> Optional[NavModule]:
    for m in MODULES:
        if m.slug == slug:
            return m
    return None
