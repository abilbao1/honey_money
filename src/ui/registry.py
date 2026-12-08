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
    # Block 1: Overview & Market
    NavModule(
        slug="dashboard",
        title="Panel de inicio",
        short_title="Inicio",
        block="Inicio y mercado",
        url="/",
        icon="home",
        status="ready",
        phase="Activa",
        summary="Resumen ejecutivo del clima macro, alertas de seguimiento DEEP, oportunidades técnicas y tareas en curso.",
    ),
    NavModule(
        slug="macro",
        title="Macro y clima de mercado",
        short_title="Macro",
        block="Inicio y mercado",
        url="/macro",
        icon="world",
        status="ready",
        phase="Fase 2",
        summary="Las 5 variables diarias sin retardo (tipos 10A/real, crédito HY/BBB, curva, VIX/VIX3M y SPY), orientación para dinero nuevo y aviso táctico.",
    ),
    # Block 2: Company Search & Analysis
    NavModule(
        slug="fast",
        title="FAST · Filtro y puntuación",
        short_title="FAST",
        block="Análisis",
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
        block="Análisis",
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
        block="Análisis",
        url="/technical",
        icon="chart-candle",
        status="ready",
        phase="Fase 2",
        summary="Gráficos interactivos con soportes, techo de valoración DEEP, rango atractivo, régimen de tendencia y plan de entrada por tramos.",
    ),
    # Block 3: Portfolio, Watchlist, Journal & News
    NavModule(
        slug="watchlist",
        title="Watchlist · Lista de seguimiento",
        short_title="Watchlist",
        block="Cartera y seguimiento",
        url="/watchlist",
        icon="eye",
        status="ready",
        phase="Fase 3",
        summary="Empresas en vigilancia por (CIK, estrategia) con precio actual, rentabilidad esperada DEEP hoy, alertas de valoración y acceso directo a revisar tesis.",
    ),
    NavModule(
        slug="portfolio",
        title="Cartera",
        short_title="Cartera",
        block="Cartera y seguimiento",
        url="/portfolio",
        icon="briefcase",
        status="ready",
        phase="Fase 3",
        summary="Posiciones reales en acciones estadounidenses, rentabilidad frente al S&P 500, riesgos, coste de oportunidad y asistente de dinero nuevo.",
    ),
    NavModule(
        slug="journal",
        title="Diario de inversión",
        short_title="Diario",
        block="Cartera y seguimiento",
        url="/journal",
        icon="book",
        status="ready",
        phase="Fase 5",
        summary="Registro automático de cada decisión: foto congelada de tesis al entrar, motivos estructurados al salir, notas fechadas y evaluación post-venta frente al S&P 500.",
    ),
    NavModule(
        slug="news",
        title="Noticias y calendario",
        short_title="Noticias y calendario",
        block="Cartera y seguimiento",
        url="/news",
        icon="calendar",
        status="ready",
        phase="Fase 4",
        summary="Titulares filtrados como contexto y calendario unificado de resultados, ex-dividendos e hitos DEEP.",
    ),
    # Block 4: Track record & Settings
    NavModule(
        slug="track-record",
        title="Registro del motor",
        short_title="Registro del motor",
        block="Control",
        url="/track-record",
        icon="trophy",
        status="ready",
        phase="Fase 7",
        summary="Comparativa histórica mecánica (2012–2026), seguimiento hacia adelante sin sesgo de supervivencia frente al S&P 500 y calibración de proyecciones DEEP frente a resultados reales.",
    ),
    NavModule(
        slug="settings",
        title="Ajustes",
        short_title="Ajustes",
        block="Control",
        url="/settings",
        icon="settings",
        status="ready",
        phase="Fase 3",
        summary="Tus preferencias (liquidez, modo de análisis, pesos, tramos, dividendos y avisos), copia de seguridad y, como apartado avanzado, la calidad de los datos SEC.",
    ),
)

BLOCK_ORDER: Tuple[str, ...] = (
    "Inicio y mercado",
    "Análisis",
    "Cartera y seguimiento",
    "Control",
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
