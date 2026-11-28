"""FastAPI application for the local federales web interface."""
from datetime import date
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from src.ui import data as D
from src.ui.jobs import job_manager
from src.ui.registry import get_module, nav_blocks


UI_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = UI_DIR / "templates"
STATIC_DIR = UI_DIR / "static"

_SAFE_TOKEN = re.compile(r"^[A-Za-z0-9._-]+$")
_SAFE_TICKER = re.compile(r"^[A-Za-z0-9.-]{1,12}$")


# ---------------------------------------------------------------------------
# Spanish display filters (no business logic; presentation only)
# ---------------------------------------------------------------------------

def _fmt_pct(v: Any, dec: int = 1, signed: bool = False) -> str:
    if v is None or v == "":
        return "—"
    try:
        f = float(v) * 100.0
    except (TypeError, ValueError):
        return "—"
    s = f"{f:+.{dec}f}" if signed else f"{f:.{dec}f}"
    return s.replace(".", ",") + " %"


def _fmt_pts(v: Any, dec: int = 2, signed: bool = False) -> str:
    if v is None or v == "":
        return "—"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    s = f"{f:+.{dec}f}" if signed else f"{f:.{dec}f}"
    return s.replace(".", ",") + " %"


def _fmt_usd(v: Any, dec: int = 2) -> str:
    if v is None or v == "":
        return "—"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    s = f"{f:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s} $"


def _fmt_num(v: Any, dec: int = 2, signed: bool = False) -> str:
    if v is None or v == "":
        return "—"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    s = f"{f:+.{dec}f}" if signed else f"{f:.{dec}f}"
    return s.replace(".", ",")


def _to_json_safe(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False)


def create_app() -> FastAPI:
    app = FastAPI(title="Federales", docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    templates.env.filters["pct"] = _fmt_pct
    templates.env.filters["pts"] = _fmt_pts
    templates.env.filters["usd"] = _fmt_usd
    templates.env.filters["num"] = _fmt_num
    templates.env.filters["tojson_safe"] = _to_json_safe

    def _ctx(request: Request, active: str, page_title: str, **extra: Any) -> Dict[str, Any]:
        return {
            "request": request,
            "active_slug": active,
            "page_title": page_title,
            "nav_blocks": nav_blocks(),
            "running_jobs": job_manager.running_count(),
            "pending_llm_count": len(D.pending_llm_queue()),
            "today_iso": date.today().isoformat(),
            **extra,
        }

    # --- Dashboard ---
    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request):
        summary = D.load_dashboard_summary()
        return templates.TemplateResponse(
            request,
            "dashboard.html",
            _ctx(request, "dashboard", "Panel de inicio", summary=summary, jobs=job_manager.list_jobs()[:5]),
        )

    # --- Macro ---
    @app.get("/macro", response_class=HTMLResponse)
    def macro_page(request: Request, cutoff: Optional[str] = None, years: int = 3):
        years = max(1, min(years, 10))
        view = D.load_macro_view(cutoff=cutoff, years=years)
        return templates.TemplateResponse(
            request,
            "macro.html",
            _ctx(request, "macro", "Macro y clima de mercado", view=view),
        )

    # --- FAST ---
    @app.get("/fast", response_class=HTMLResponse)
    def fast_page(request: Request, run: Optional[str] = None):
        view = D.load_fast_run_view(run_name=run)
        return templates.TemplateResponse(
            request,
            "fast.html",
            _ctx(request, "fast", "FAST · Filtro y puntuación", view=view),
        )

    @app.get("/api/fast/{run_name}/companies")
    def api_fast_companies(run_name: str):
        if not _SAFE_TOKEN.match(run_name):
            raise HTTPException(status_code=400, detail="Nombre de corte inválido")
        view = D.load_fast_run_view(run_name=run_name)
        if not view["available"] or view["selected"]["name"] != run_name:
            raise HTTPException(status_code=404, detail="Corte FAST no encontrado")
        return JSONResponse({"companies": view["companies"]})

    # --- DEEP ---
    @app.get("/deep", response_class=HTMLResponse)
    def deep_index(request: Request, strategy: Optional[str] = None, all_versions: bool = False):
        view = D.list_deep_analyses(strategy_filter=strategy or None, latest_only=not all_versions)
        return templates.TemplateResponse(
            request,
            "deep_index.html",
            _ctx(request, "deep", "DEEP · Análisis fundamental", view=view, all_versions=all_versions),
        )

    @app.get("/deep/{analysis_id}", response_class=HTMLResponse)
    def deep_detail(request: Request, analysis_id: int):
        view = D.load_deep_company_view(analysis_id)
        if not view:
            raise HTTPException(status_code=404, detail="Análisis DEEP no encontrado")
        return templates.TemplateResponse(
            request,
            "deep_detail.html",
            _ctx(request, "deep", f"{view['ticker']} — DEEP ({view['cutoff']})", view=view),
        )

    # --- Technical ---
    @app.get("/technical", response_class=HTMLResponse)
    def technical_page(request: Request, ticker: Optional[str] = None):
        view = D.load_technical_view(ticker=ticker)
        return templates.TemplateResponse(
            request,
            "technical.html",
            _ctx(request, "technical", "Análisis técnico y plan de entrada", view=view),
        )

    # --- Upcoming planned modules ---
    @app.get("/upcoming/{slug}", response_class=HTMLResponse)
    def upcoming_module(request: Request, slug: str):
        mod = get_module(slug)
        if not mod:
            raise HTTPException(status_code=404, detail="Módulo no encontrado")
        return templates.TemplateResponse(
            request,
            "upcoming.html",
            _ctx(request, mod.slug, mod.title, module=mod),
        )

    # --- Background Jobs (HTMX endpoints) ---
    @app.get("/jobs", response_class=HTMLResponse)
    def jobs_page(request: Request):
        return templates.TemplateResponse(
            request,
            "jobs.html",
            _ctx(
                request,
                "jobs",
                "Centro de tareas",
                jobs=job_manager.list_jobs(),
                strategies=D.list_strategies(),
                runs=D.list_fast_runs(),
                queue=D.pending_llm_queue(),
            ),
        )

    @app.get("/jobs/panel", response_class=HTMLResponse)
    def jobs_panel(request: Request):
        return templates.TemplateResponse(
            request,
            "partials/jobs_panel.html",
            {"request": request, "jobs": job_manager.list_jobs()},
        )

    @app.get("/jobs/badge", response_class=HTMLResponse)
    def jobs_badge(request: Request):
        return templates.TemplateResponse(
            request,
            "partials/jobs_badge.html",
            {"request": request, "running_jobs": job_manager.running_count()},
        )

    @app.post("/jobs/run", response_class=HTMLResponse)
    def jobs_run(
        request: Request,
        action: str = Form(...),
        strategy: str = Form("value-investing"),
        cutoff: str = Form(""),
        ticker: str = Form(""),
        offline: Optional[str] = Form(None),
        explain: Optional[str] = Form(None),
    ):
        is_offline = offline in ("1", "true", "on", "yes")
        is_explain = explain in ("1", "true", "on", "yes")
        clean_cutoff = cutoff.strip()
        if clean_cutoff and not re.match(r"^\d{4}-\d{2}-\d{2}$", clean_cutoff):
            raise HTTPException(status_code=400, detail="Fecha inválida (usa AAAA-MM-DD)")

        clean_tickers: List[str] = []
        if ticker.strip():
            for tok in re.split(r"[\s,]+", ticker.strip().upper()):
                if tok:
                    if not _SAFE_TICKER.match(tok):
                        raise HTTPException(status_code=400, detail=f"Ticker inválido: {tok}")
                    clean_tickers.append(tok)

        cli_args: List[str]
        label: str
        if action == "macro":
            cli_args = ["macro"]
            if clean_cutoff:
                cli_args += ["--cutoff", clean_cutoff]
            if is_offline:
                cli_args.append("--offline")
            if is_explain:
                cli_args.append("--explain")
            label = f"Macro ({clean_cutoff or 'hoy'})" + (" + explicación" if is_explain else "")
        elif action == "technical":
            cli_args = ["technical"]
            if clean_tickers:
                cli_args += ["--only", *clean_tickers]
            if clean_cutoff:
                cli_args += ["--cutoff", clean_cutoff]
            if is_offline:
                cli_args.append("--offline")
            if is_explain:
                cli_args.append("--explain")
            label = "Técnico (" + (", ".join(clean_tickers) if clean_tickers else "todas DEEP") + ")"
        elif action == "deep_check":
            cli_args = ["deep", "check"]
            if clean_cutoff:
                cli_args += ["--cutoff", clean_cutoff]
            if clean_tickers:
                cli_args += ["--only", *clean_tickers]
            label = "Seguimiento DEEP (" + (", ".join(clean_tickers) if clean_tickers else "todas") + ")"
        elif action == "fast_run":
            if not _SAFE_TOKEN.match(strategy):
                raise HTTPException(status_code=400, detail="Estrategia inválida")
            cli_args = ["run", "--strategy", strategy]
            if is_offline:
                cli_args.append("--offline")
                cli_args += ["--cutoff", clean_cutoff or date.today().isoformat()]
            label = f"FAST ({strategy})" + (" offline" if is_offline else " online")
        else:
            raise HTTPException(status_code=400, detail=f"Acción no soportada: {action}")

        job = job_manager.start(action=action, label=label, cli_args=cli_args)
        if request.headers.get("HX-Request"):
            return templates.TemplateResponse(
                request,
                "partials/jobs_panel.html",
                {"request": request, "jobs": job_manager.list_jobs(), "flash_job": job.label},
            )
        return JSONResponse({"job": job.to_dict()})

    @app.post("/jobs/{job_id}/cancel", response_class=HTMLResponse)
    def jobs_cancel(request: Request, job_id: str):
        job_manager.cancel(job_id)
        return templates.TemplateResponse(
            request,
            "partials/jobs_panel.html",
            {"request": request, "jobs": job_manager.list_jobs()},
        )

    return app
