"""FastAPI application for the local federales web interface."""
from datetime import date
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from src.db import connect
from src.portfolio import store as pf_store
from src.portfolio.market import industry_label, sector_label
from src.screening.config.settings import settings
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
    return s.replace(".", ",") + "\u00a0%"


def _fmt_pts(v: Any, dec: int = 2, signed: bool = False) -> str:
    if v is None or v == "":
        return "—"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    s = f"{f:+.{dec}f}" if signed else f"{f:.{dec}f}"
    return s.replace(".", ",") + "\u00a0%"


def _fmt_usd(v: Any, dec: int = 2, signed: bool = False) -> str:
    if v is None or v == "":
        return "—"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    fmt = f"{f:+,.{dec}f}" if signed else f"{f:,.{dec}f}"
    s = fmt.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s}\u00a0$"


def _fmt_eur(v: Any, dec: int = 2, signed: bool = False) -> str:
    if v is None or v == "":
        return "—"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    fmt = f"{f:+,.{dec}f}" if signed else f"{f:,.{dec}f}"
    s = fmt.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s}\u00a0€"


def _fmt_num(v: Any, dec: int = 2, signed: bool = False) -> str:
    if v is None or v == "":
        return "—"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    s = f"{f:+.{dec}f}" if signed else f"{f:.{dec}f}"
    return s.replace(".", ",")


_STATES_ES = {
    "estres": "estrés", "panico": "pánico", "ensanchandose": "ensanchándose", "estrechandose": "estrechándose",
    "empinandose_tras_inversion": "empinándose tras una inversión", "sin_dato": "sin dato", "correccion": "corrección",
    "bajo_media_200": "bajo la media de 200 sesiones", "mercado_bajista": "mercado bajista", "invertida": "invertida",
}


def _fmt_state(v: Any) -> str:
    """Internal state codes (estrechandose, sin_dato…) as readable Spanish."""
    s = str(v or "")
    return _STATES_ES.get(s, s.replace("_", " "))


def _fmt_plan_status(v: Any) -> str:
    from src.technical.report import STATUS_ES

    return STATUS_ES.get(str(v or ""), str(v or "—"))


def _to_json_safe(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False)


def _opt_float(raw: Optional[str]) -> Optional[float]:
    if raw is None or not str(raw).strip():
        return None
    return float(str(raw).strip().replace(",", "."))


def _redirect_msg(url: str, msg: str = "", err: str = "") -> RedirectResponse:
    sep = "&" if "?" in url else "?"
    if err:
        return RedirectResponse(f"{url}{sep}err={quote(err)}", status_code=303)
    if msg:
        return RedirectResponse(f"{url}{sep}msg={quote(msg)}", status_code=303)
    return RedirectResponse(url, status_code=303)


def create_app() -> FastAPI:
    app = FastAPI(title="Federales", docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    templates.env.filters["pct"] = _fmt_pct
    templates.env.filters["sector"] = sector_label
    templates.env.filters["industry"] = industry_label
    templates.env.filters["strategy"] = D.strategy_label
    templates.env.filters["state"] = _fmt_state
    from src.user_settings import NO_LLM_BLIND_SPOTS
    templates.env.globals["no_llm_blind_spots"] = NO_LLM_BLIND_SPOTS
    templates.env.filters["plan_status"] = _fmt_plan_status
    templates.env.filters["pts"] = _fmt_pts
    templates.env.filters["usd"] = _fmt_usd
    templates.env.filters["eur"] = _fmt_eur
    templates.env.filters["num"] = _fmt_num
    templates.env.filters["tojson_safe"] = _to_json_safe

    def _ctx(request: Request, active: str, page_title: str, **extra: Any) -> Dict[str, Any]:
        from src.deep import llm as deep_llm

        return {
            "request": request,
            "active_slug": active,
            "page_title": page_title,
            "nav_blocks": nav_blocks(),
            "running_jobs": job_manager.running_count(),
            "llm_queue": D.llm_queue_state(job_manager.running_count() > 0),
            "llm_enabled": deep_llm.is_llm_enabled(),
            "llm_mode_label": deep_llm.mode_label(deep_llm.mode()),
            "today_iso": date.today().isoformat(),
            "flash_msg": request.query_params.get("msg", ""),
            "flash_err": request.query_params.get("err", ""),
            **extra,
        }

    # --- Minimalist Dashboard (4 clean blocks) ---
    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request):
        summary = D.load_dashboard_summary()
        return templates.TemplateResponse(
            request,
            "dashboard.html",
            _ctx(request, "dashboard", "Inicio", summary=summary),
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

    @app.get("/deep/{analysis_id}/diff", response_class=HTMLResponse)
    def deep_diff_page(request: Request, analysis_id: int, prev: Optional[int] = None):
        view = D.load_deep_diff_view(analysis_id, prev_analysis_id=prev)
        if not view:
            raise HTTPException(status_code=404, detail="Análisis DEEP no encontrado")
        return templates.TemplateResponse(
            request,
            "deep_diff.html",
            _ctx(request, "deep", f"{view['ticker']} — Diferencias DEEP", view=view),
        )

    @app.post("/deep/{analysis_id}/reconcile")
    def deep_reconcile_trigger(analysis_id: int, prev: Optional[int] = Form(None)):
        from src.deep import llm as deep_llm, reconcile as REC

        conn = connect()
        try:
            llm_on = deep_llm.is_llm_enabled(conn)
            res = REC.reconcile(conn, analysis_id, prev_analysis_id=prev, run_llm=llm_on)
            if not res:
                return _redirect_msg(f"/deep/{analysis_id}", err="No existe un análisis anterior con LLM de la misma estrategia para conciliar.")
            st = res["status"]
            if not llm_on:
                msg = "Modo mecánico activo: solo se actualizan las diferencias calculadas en Python (activa el modo con LLM en Ajustes para pedir la lectura narrativa)."
            elif st == "waiting":
                msg = "Petición de conciliación enviada a la cola de deep-llm. Contéstala y recarga esta página."
            elif st == "done":
                msg = "Conciliación completada y validada."
            else:
                msg = f"Conciliación actualizada (estado: {st})."
            dest = f"/deep/{analysis_id}/diff" + (f"?prev={prev}" if prev else "")
            return _redirect_msg(dest, msg=msg)
        except Exception as exc:
            return _redirect_msg(f"/deep/{analysis_id}/diff", err=str(exc))
        finally:
            conn.close()

    # --- Technical ---
    @app.get("/technical", response_class=HTMLResponse)
    def technical_page(request: Request, ticker: Optional[str] = None, strategy: Optional[str] = None):
        view = D.load_technical_view(ticker=ticker, strategy_id=strategy)
        return templates.TemplateResponse(
            request,
            "technical.html",
            _ctx(request, "technical", "Análisis técnico y plan de entrada", view=view),
        )

    # --- Watchlist (Phase 3) ---
    @app.get("/watchlist", response_class=HTMLResponse)
    def watchlist_page(request: Request):
        view = D.load_watchlist_view()
        return templates.TemplateResponse(
            request,
            "watchlist.html",
            _ctx(request, "watchlist", "Watchlist · Lista de seguimiento", view=view),
        )

    @app.post("/watchlist/add")
    def watchlist_add(
        ticker: str = Form(...),
        strategy_id: str = Form("VALUE_INVESTING"),
        target_price: Optional[str] = Form(None),
        notes: str = Form(""),
        return_to: str = Form("/watchlist"),
    ):
        dest = return_to if return_to.startswith("/") else "/watchlist"
        conn = connect()
        try:
            item = pf_store.add_to_watchlist(
                conn,
                ticker_or_cik=ticker,
                strategy_id=strategy_id,
                target_price=_opt_float(target_price),
                notes=notes,
            )
            return _redirect_msg(dest, msg=f"{item['ticker']} ({item['strategy_id']}) añadida a Watchlist.")
        except Exception as exc:
            return _redirect_msg(dest, err=str(exc))
        finally:
            conn.close()

    @app.post("/watchlist/{item_id}/update")
    def watchlist_update(
        item_id: int,
        target_price: Optional[str] = Form(None),
        notes: str = Form(""),
    ):
        conn = connect()
        try:
            it = pf_store.update_watchlist_item(conn, item_id, target_price=_opt_float(target_price), notes=notes)
            return _redirect_msg("/watchlist", msg=f"{it['ticker']} actualizada en Watchlist.")
        except Exception as exc:
            return _redirect_msg("/watchlist", err=str(exc))
        finally:
            conn.close()

    @app.post("/watchlist/{item_id}/archive")
    def watchlist_archive(item_id: int, reason: str = Form("")):
        conn = connect()
        try:
            it = pf_store.archive_watchlist_item(conn, item_id, reason=reason)
            return _redirect_msg("/watchlist", msg=f"{it['ticker']} archivada (el histórico se conserva).")
        except Exception as exc:
            return _redirect_msg("/watchlist", err=str(exc))
        finally:
            conn.close()

    @app.post("/watchlist/{item_id}/reactivate")
    def watchlist_reactivate(item_id: int):
        conn = connect()
        try:
            it = pf_store.reactivate_watchlist_item(conn, item_id)
            return _redirect_msg("/watchlist", msg=f"{it['ticker']} reactivada en Watchlist.")
        except Exception as exc:
            return _redirect_msg("/watchlist", err=str(exc))
        finally:
            conn.close()

    # --- Portfolio (Phase 3) ---
    @app.get("/portfolio", response_class=HTMLResponse)
    def portfolio_page(
        request: Request,
        prefill_ticker: str = "",
        prefill_strategy: str = "",
    ):
        view = D.load_portfolio_view()
        return templates.TemplateResponse(
            request,
            "portfolio.html",
            _ctx(
                request,
                "portfolio",
                "Portfolio · Cartera",
                view=view,
                prefill_ticker=prefill_ticker.upper(),
                prefill_strategy=prefill_strategy,
            ),
        )

    @app.get("/api/portfolio/autofill")
    def api_portfolio_autofill(ticker: str, trade_date: Optional[str] = None):
        tk = ticker.strip().upper()
        if not tk or not _SAFE_TICKER.match(tk):
            raise HTTPException(status_code=400, detail="Ticker inválido")
        conn = connect()
        try:
            info = pf_store.lookup_autofill(conn, tk, trade_date=trade_date, online=False)
            return JSONResponse(info)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        finally:
            conn.close()

    @app.get("/api/portfolio/price-check")
    def api_portfolio_price_check(ticker: str, trade_date: str = "", price_usd: str = ""):
        conn = connect()
        try:
            warn = pf_store.check_trade_price(conn, ticker, trade_date or date.today().isoformat(),
                                              float(price_usd.replace(",", ".")))
            return JSONResponse({"warning": warn["message"] if warn else None})
        except ValueError:
            return JSONResponse({"warning": None})     # the trade form reports invalid input itself
        finally:
            conn.close()

    @app.post("/portfolio/trade")
    def portfolio_trade(
        ticker: str = Form(...),
        trade_type: str = Form("BUY"),
        trade_date: str = Form(""),
        shares: str = Form(...),
        price_usd: str = Form(...),
        strategy_id: str = Form(""),
        fx_eurusd: str = Form(""),
        commission_usd: str = Form("0"),
        notes: str = Form(""),
        close_reason: str = Form(""),
        exit_reason: str = Form(""),
        target_weight_pct: str = Form(""),
        price_confirmed: str = Form(""),
        return_to: str = Form("/portfolio"),
    ):
        dest = return_to if return_to.startswith("/") else "/portfolio"
        conn = connect()
        try:
            px = float(price_usd.replace(",", "."))
            if price_confirmed != "1":
                warn = pf_store.check_trade_price(conn, ticker, trade_date or date.today().isoformat(), px)
                if warn:
                    return _redirect_msg(dest, err=warn["message"] + " No se ha registrado: vuelve a enviarla y confirma el aviso.")
            tw_raw = _opt_float(target_weight_pct)
            tw = (tw_raw / 100.0) if tw_raw is not None else None
            is_sell = str(trade_type or "").strip().upper() == "SELL"
            res = pf_store.record_trade(
                conn,
                ticker_or_cik=ticker,
                trade_type=trade_type,
                trade_date=trade_date or date.today().isoformat(),
                shares=float(shares.replace(",", ".")),
                price_usd=px,
                strategy_id=strategy_id or None,
                fx_eurusd=_opt_float(fx_eurusd),
                commission_usd=_opt_float(commission_usd) or 0.0,
                notes=notes,
                close_reason=close_reason,
                exit_reason=exit_reason,
                target_weight=tw,
                require_exit_reason=is_sell,
                online=False,
            )
            tr = res["trade"]
            kind_es = "Compra" if tr["trade_type"] == "BUY" else "Venta"
            snap_msg = ""
            if tr["trade_type"] == "BUY" and res.get("snapshot"):
                snap_msg = " Foto de tesis congelada en el Diario." if res["snapshot"].get("has_deep") else " Registrada en el Diario (sin tesis DEEP)."
            return _redirect_msg(
                dest,
                msg=f"{kind_es} registrada: {_fmt_num(tr['shares'], 4).rstrip('0').rstrip(',')} acc. de {tr['ticker']} a {_fmt_usd(tr['price_usd'])}.{snap_msg}",
            )
        except Exception as exc:
            return _redirect_msg(dest, err=str(exc))
        finally:
            conn.close()

    @app.post("/portfolio/trade/{trade_id}/void")
    def portfolio_trade_void(trade_id: int):
        conn = connect()
        try:
            pos = pf_store.void_trade(conn, trade_id)
            return _redirect_msg("/portfolio", msg=f"Operación #{trade_id} anulada en {pos['ticker']} (sin borrado físico).")
        except Exception as exc:
            return _redirect_msg("/portfolio", err=str(exc))
        finally:
            conn.close()

    @app.post("/portfolio/position/{position_id}/strategy")
    def portfolio_assign_strategy(position_id: int, strategy_id: str = Form(...)):
        conn = connect()
        try:
            pos = pf_store.assign_position_strategy(conn, position_id, strategy_id)
            return _redirect_msg("/portfolio", msg=f"Estrategia {pos['strategy_id']} asignada a {pos['ticker']}.")
        except Exception as exc:
            return _redirect_msg("/portfolio", err=str(exc))
        finally:
            conn.close()

    @app.post("/portfolio/split")
    def portfolio_split(
        ticker: str = Form(...),
        split_date: str = Form(...),
        ratio: str = Form(...),
    ):
        conn = connect()
        try:
            sp = pf_store.record_split(conn, ticker, split_date, float(ratio.replace(",", ".")), source="manual")
            return _redirect_msg("/portfolio", msg=f"Split {sp['ratio']:g}:1 registrado para {sp['ticker']} ({sp['split_date']}).")
        except Exception as exc:
            return _redirect_msg("/portfolio", err=str(exc))
        finally:
            conn.close()

    @app.post("/portfolio/dividend/manual")
    def portfolio_dividend_manual(
        ticker: str = Form(...),
        ex_date: str = Form(...),
        amount_per_share_usd: str = Form(...),
        shares_at_ex: str = Form(""),
        withholding_pct: str = Form("15"),
        fx_eurusd: str = Form(""),
    ):
        conn = connect()
        try:
            wh = (float(withholding_pct.replace(",", ".")) / 100.0) if withholding_pct.strip() else None
            dv = pf_store.record_manual_dividend(
                conn,
                ticker_or_cik=ticker,
                ex_date=ex_date,
                amount_per_share_usd=float(amount_per_share_usd.replace(",", ".")),
                shares_at_ex=_opt_float(shares_at_ex),
                withholding_rate=wh,
                fx_eurusd=_opt_float(fx_eurusd),
                online=False,
            )
            return _redirect_msg("/portfolio", msg=f"Dividendo registrado: {dv['ticker']} ({dv['net_usd']:.2f} $ netos).")
        except Exception as exc:
            return _redirect_msg("/portfolio", err=str(exc))
        finally:
            conn.close()

    @app.post("/portfolio/dividend/{div_id}/decide")
    def portfolio_dividend_decide(
        div_id: int,
        action: str = Form(...),
        withholding_pct: str = Form(""),
        amount_per_share_usd: str = Form(""),
        fx_eurusd: str = Form(""),
    ):
        conn = connect()
        try:
            wh = (float(withholding_pct.replace(",", ".")) / 100.0) if withholding_pct.strip() else None
            dv = pf_store.decide_dividend(
                conn,
                div_id=div_id,
                action=action,
                withholding_rate=wh,
                amount_per_share_usd=_opt_float(amount_per_share_usd),
                fx_eurusd=_opt_float(fx_eurusd),
            )
            label = "confirmado" if dv["status"] == "confirmed" else "descartado"
            return _redirect_msg("/portfolio", msg=f"Dividendo de {dv['ticker']} ({dv['ex_date']}) {label}.")
        except Exception as exc:
            return _redirect_msg("/portfolio", err=str(exc))
        finally:
            conn.close()

    # --- Settings · Data Quality (`federales health`, Task 3.6) ---
    @app.get("/settings", response_class=HTMLResponse)
    def settings_page(request: Request):
        view = D.load_settings_health_view()
        return templates.TemplateResponse(
            request,
            "settings.html",
            _ctx(request, "settings", "Ajustes", view=view, user=D.load_user_settings_view()),
        )

    @app.post("/settings/user")
    async def settings_user_save(request: Request):
        from src import user_settings

        form = await request.form()
        conn = connect()
        try:
            # An emptied field goes back to its default.
            values = {}
            for k in (s["key"] for s in user_settings.SETTINGS if s["key"] in form):
                raw = str(form[k]).strip()
                values[k] = user_settings.validate(k, raw) if raw else user_settings.default(k)
            changed = user_settings.save(conn, values)
            return _redirect_msg("/settings", msg=f"Ajustes guardados ({len(changed)} cambiados)." if changed else "Sin cambios.")
        except ValueError as exc:
            return _redirect_msg("/settings", err=str(exc))
        finally:
            conn.close()

    @app.post("/settings/user/reset")
    def settings_user_reset():
        from src import user_settings

        conn = connect()
        try:
            user_settings.reset(conn)
            return _redirect_msg("/settings", msg="Ajustes restablecidos a los valores por defecto.")
        finally:
            conn.close()

    @app.get("/settings/backup")
    def settings_backup():
        from src.db import backup_bytes

        return Response(
            content=backup_bytes(),
            media_type="application/vnd.sqlite3",
            headers={"Content-Disposition": f'attachment; filename="federales_{date.today().isoformat()}.db"'},
        )

    @app.post("/settings/health/proposal/{proposal_id}/decide")
    def settings_health_decide(
        proposal_id: int,
        action: str = Form(...),
        prop_type: str = Form(""),
        concept: str = Form(""),
        tag: str = Form(""),
    ):
        from src.financials import health

        accept = action.strip().lower() == "accept"
        override = None
        if accept and (prop_type.strip() or concept.strip() or tag.strip()):
            override = {
                "type": prop_type.strip(),
                "concept": concept.strip(),
                "tag": tag.strip(),
            }
        conn = connect()
        try:
            result = health.decide(conn, proposal_id, accept=accept, override=override)
            extra = (
                " Sube la versión de config/financial_data.json: la próxima ejecución volverá a extraer los datos."
                if accept and "financial_data.json" in result
                else ""
            )
            return _redirect_msg("/settings", msg=f"Propuesta #{proposal_id}: {result}.{extra}")
        except Exception as exc:
            return _redirect_msg("/settings", err=str(exc))
        finally:
            conn.close()

    # --- News, Events & Unified Calendar (Phase 4) ---
    @app.get("/news", response_class=HTMLResponse)
    def news_calendar_page(
        request: Request,
        scope: str = "all",
        event_type: str = "all",
        agenda_days: int = 30,
        show_resolved: bool = False,
    ):
        clean_scope = scope if scope in ("all", "portfolio", "watchlist") else "all"
        clean_type = event_type if event_type in ("all", "earnings", "dividend", "milestone") else "all"
        view = D.load_news_calendar_view(
            scope=clean_scope,
            event_type=clean_type,
            agenda_days=agenda_days,
            show_resolved=show_resolved,
        )
        return templates.TemplateResponse(
            request,
            "news_calendar.html",
            _ctx(request, "news", "Noticias, eventos y calendario", view=view),
        )

    @app.get("/api/calendar/events")
    def api_calendar_events(
        start: Optional[str] = None,
        end: Optional[str] = None,
        scope: str = "all",
        event_type: str = "all",
    ):
        from datetime import timedelta

        today = date.today()
        s = (start or (today - timedelta(days=30)).isoformat())[:10]
        e = (end or (today + timedelta(days=180)).isoformat())[:10]
        clean_scope = scope if scope in ("all", "portfolio", "watchlist") else "all"
        clean_type = event_type if event_type in ("all", "earnings", "dividend", "milestone") else "all"
        return JSONResponse(D.calendar_events_for_fullcalendar(s, e, scope=clean_scope, event_type=clean_type))

    @app.post("/monitoring/events/{event_id}/status")
    def monitoring_event_status(
        event_id: int,
        status: str = Form(...),
        return_to: str = Form("/"),
    ):
        from src.monitoring.triggers import update_event_status

        dest = return_to if return_to.startswith("/") else "/"
        conn = connect()
        try:
            ev = update_event_status(conn, event_id, status)
            lbl = {"read": "marcado como leído", "dismissed": "descartado", "unread": "reabierto", "resolved": "resuelto"}.get(ev["status"], ev["status"])
            return _redirect_msg(dest, msg=f"Aviso de {ev['ticker']} {lbl}.")
        except Exception as exc:
            return _redirect_msg(dest, err=str(exc))
        finally:
            conn.close()

    @app.post("/monitoring/weekly-reviewed")
    def monitoring_weekly_reviewed(return_to: str = Form("/")):
        from src.monitoring.triggers import mark_weekly_reviewed

        dest = return_to if return_to.startswith("/") else "/"
        conn = connect()
        try:
            mark_weekly_reviewed(conn)
            return _redirect_msg(dest, msg="Revisión semanal registrada. El próximo resumen partirá desde hoy.")
        except Exception as exc:
            return _redirect_msg(dest, err=str(exc))
        finally:
            conn.close()

    # --- Phase 5: Investment Journal, New Money Assistant & 360° Company View ---
    @app.get("/journal", response_class=HTMLResponse)
    def journal_page(
        request: Request,
        ticker: Optional[str] = None,
        strategy: Optional[str] = None,
    ):
        view = D.load_journal_view(ticker_filter=ticker, strategy_filter=strategy)
        return templates.TemplateResponse(
            request,
            "journal.html",
            _ctx(request, "journal", "Diario de inversión", view=view),
        )

    @app.post("/journal/note")
    def journal_note_add(
        ticker: str = Form(...),
        content: str = Form(...),
        note_date: str = Form(""),
        tag: str = Form("reflexion"),
        strategy_id: str = Form(""),
        position_id: str = Form(""),
        return_to: str = Form("/journal"),
    ):
        from src.portfolio import journal as pf_journal

        dest = return_to if return_to.startswith("/") else "/journal"
        conn = connect()
        try:
            pid = int(position_id) if position_id.strip().isdigit() else None
            n = pf_journal.add_note(
                conn,
                ticker_or_cik=ticker,
                content=content,
                note_date=note_date or date.today().isoformat(),
                tag=tag,
                strategy_id=strategy_id,
                position_id=pid,
            )
            return _redirect_msg(dest, msg=f"Nota guardada para {n['ticker']} ({n['note_date']}).")
        except Exception as exc:
            return _redirect_msg(dest, err=str(exc))
        finally:
            conn.close()

    @app.post("/journal/note/{note_id}/archive")
    def journal_note_archive(note_id: int, return_to: str = Form("/journal")):
        from src.portfolio import journal as pf_journal

        dest = return_to if return_to.startswith("/") else "/journal"
        conn = connect()
        try:
            n = pf_journal.archive_note(conn, note_id)
            return _redirect_msg(dest, msg=f"Nota de {n['ticker']} archivada (conservada en base de datos).")
        except Exception as exc:
            return _redirect_msg(dest, err=str(exc))
        finally:
            conn.close()

    @app.get("/allocate", response_class=HTMLResponse)
    def allocate_page(
        request: Request,
        amount: float = 1000.0,
        currency: str = "EUR",
        strategy: Optional[str] = None,
    ):
        view = D.load_allocate_view(amount=amount, currency=currency, strategy_filter=strategy or None)
        return templates.TemplateResponse(
            request,
            "allocate.html",
            _ctx(request, "allocate", "Asistente de dinero nuevo", view=view),
        )

    @app.get("/company/search")
    def company_search(q: str = ""):
        tok = q.strip().upper()
        if not tok or not _SAFE_TICKER.match(tok):
            return _redirect_msg("/", err="Introduce un ticker o CIK estadounidense válido (ej. DECK).")
        return RedirectResponse(f"/company/{quote(tok)}", status_code=303)

    @app.get("/company/{ticker_or_cik}", response_class=HTMLResponse)
    def company_360_page(
        request: Request,
        ticker_or_cik: str,
        strategy: Optional[str] = None,
        tab: str = "resumen",
        analysis_id: Optional[int] = None,
    ):
        tok = ticker_or_cik.strip()
        if not tok or not _SAFE_TICKER.match(tok):
            raise HTTPException(status_code=400, detail="Ticker o CIK inválido")
        view = D.load_company_360_view(
            ticker_or_cik=tok,
            strategy_id=strategy or None,
            analysis_id=analysis_id,
            active_tab=tab,
        )
        if not view:
            raise HTTPException(status_code=404, detail=f"Empresa «{tok}» no encontrada en el universo estadounidense.")
        return templates.TemplateResponse(
            request,
            "company_360.html",
            _ctx(request, "portfolio", f"{view['ticker']} — Vista 360°", view=view),
        )

    @app.post("/company/{ticker_or_cik}/target-weight")
    def company_target_weight(
        ticker_or_cik: str,
        target_weight_pct: str = Form(""),
        strategy_id: str = Form(""),
        return_to: str = Form(""),
    ):
        dest = return_to if return_to.startswith("/") else f"/company/{ticker_or_cik.strip().upper()}"
        conn = connect()
        try:
            raw = _opt_float(target_weight_pct)
            tw = (raw / 100.0) if raw is not None else None
            res = pf_store.set_company_target_weight(conn, ticker_or_cik, tw, strategy_id=strategy_id or None)
            lbl = f"{res['target_weight']*100:.1f} %" if res["target_weight"] is not None else "recomendación por defecto"
            return _redirect_msg(dest, msg=f"Peso objetivo de {res['ticker']} actualizado a {lbl}.")
        except Exception as exc:
            return _redirect_msg(dest, err=str(exc))
        finally:
            conn.close()

    # --- Track record & Historical strategy comparison (Fase 7) ---
    @app.get("/track-record", response_class=HTMLResponse)
    def track_record_page(
        request: Request,
        tab: str = "history",
        strategy: Optional[str] = None,
        controls: int = 0,
    ):
        from src.study import track_record as TR

        active_tab = tab if tab in ("history", "forward", "calibration") else "history"
        include_ctrl = bool(controls)
        study_view = TR.load_study_summary()
        conn = connect()
        try:
            fwd_view = TR.load_forward_registry(
                conn,
                include_controls=include_ctrl,
                strategy_filter=strategy or None,
            )
            cal_view = TR.load_projection_calibration(conn, include_controls=include_ctrl)
        finally:
            conn.close()
        return templates.TemplateResponse(
            request,
            "track_record.html",
            _ctx(
                request,
                "track-record",
                "Registro del motor",
                active_tab=active_tab,
                study=study_view,
                forward=fwd_view,
                calibration=cal_view,
                include_controls=include_ctrl,
            ),
        )

    @app.get("/track-record/report.{ext}")
    def track_record_report_file(ext: str):
        from src.study import track_record as TR

        if ext not in ("md", "html"):
            raise HTTPException(status_code=404, detail="Formato no disponible")
        path = TR.study_dir() / f"report.{ext}"
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Informe aún no generado")
        media = "text/markdown; charset=utf-8" if ext == "md" else "text/html; charset=utf-8"
        if ext == "md":
            return FileResponse(str(path), media_type=media, filename="comparativa_estrategias.md")
        return FileResponse(str(path), media_type=media)

    # --- Upcoming planned modules ---
    @app.get("/upcoming/{slug}", response_class=HTMLResponse)
    def upcoming_module(request: Request, slug: str):
        if slug == "news":
            return RedirectResponse("/news", status_code=303)
        if slug == "journal":
            return RedirectResponse("/journal", status_code=303)
        if slug == "track-record":
            return RedirectResponse("/track-record", status_code=303)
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
                **D.llm_queue_state(job_manager.running_count() > 0),
            ),
        )

    @app.get("/jobs/queue", response_class=HTMLResponse)
    def jobs_queue(request: Request, compact: bool = False):
        return templates.TemplateResponse(
            request,
            "partials/llm_queue.html",
            {"request": request, "compact": compact, **D.llm_queue_state(job_manager.running_count() > 0)},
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

    @app.get("/jobs/update-banner/{job_id}", response_class=HTMLResponse)
    def jobs_update_banner(request: Request, job_id: str):
        job = job_manager.get_job(job_id)
        if not job:
            return HTMLResponse("")
        resp = templates.TemplateResponse(
            request,
            "partials/update_banner.html",
            {"request": request, "job": job},
        )
        if job["status"] == "done":
            resp.headers["HX-Refresh"] = "true"
        return resp

    @app.post("/jobs/run", response_class=HTMLResponse)
    def jobs_run(
        request: Request,
        action: str = Form(...),
        strategy: str = Form("value-investing"),
        cutoff: str = Form(""),
        ticker: str = Form(""),
        run_name: str = Form(""),
        offline: Optional[str] = Form(None),
        explain: Optional[str] = Form(None),
        inline_banner: Optional[str] = Form(None),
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
        if action == "update_full":
            cli_args = ["update"]
            if clean_cutoff:
                cli_args += ["--cutoff", clean_cutoff]
            if is_offline:
                cli_args.append("--offline")
            label = "Actualización completa (precios, Macro, SEC/Insiders, noticias y calendario)"
        elif action == "update_fast":
            cli_args = ["update", "--fast"]
            if clean_cutoff:
                cli_args += ["--cutoff", clean_cutoff]
            if is_offline:
                cli_args.append("--offline")
            label = "Actualización rápida (precios, EUR/USD, rent. esperada y Macro)"
        elif action == "deep_review":
            if not clean_tickers:
                raise HTTPException(status_code=400, detail="Indica un ticker para «Revisar DEEP»")
            cli_args = ["deep", "review", "--only", *clean_tickers]
            if strategy and _SAFE_TOKEN.match(strategy):
                cli_args += ["--strategy", strategy]
            if clean_cutoff:
                cli_args += ["--cutoff", clean_cutoff]
            if is_offline:
                cli_args.append("--offline")
            label = f"Revisar DEEP a ciegas ({', '.join(clean_tickers)})"
        elif action == "macro":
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
        elif action == "deep_resume":
            cli_args = ["deep", "resume"]
            if is_offline:
                cli_args.append("--offline")
            label = "Continuar DEEP (análisis en curso)"
        elif action == "deep_single":
            if not clean_tickers:
                raise HTTPException(status_code=400, detail="Indica un ticker para analizar en DEEP")
            if not run_name or not _SAFE_TOKEN.match(run_name):
                # Find latest FAST run matching strategy if run_name not specified
                all_runs = D.list_fast_runs()
                sid = strategy.strip().upper().replace("-", "_")
                match = next((r for r in all_runs if r["strategy_id"] == sid), all_runs[0] if all_runs else None)
                if not match:
                    raise HTTPException(status_code=404, detail="No existe ningún corte FAST disponible")
                run_path = match["path"]
            else:
                run_path = str(settings.DATA_DIR / "runs" / run_name)
                if not Path(run_path).is_dir():
                    raise HTTPException(status_code=404, detail="Corte FAST no encontrado")
            cli_args = ["deep", "--run-dir", run_path, "--only", *clean_tickers]
            if is_offline:
                cli_args.append("--offline")
            label = f"DEEP ({', '.join(clean_tickers)})"
        elif action == "health_review":
            if not run_name or not _SAFE_TOKEN.match(run_name):
                raise HTTPException(status_code=400, detail="Nombre de corte inválido")
            run_path = str(settings.DATA_DIR / "runs" / run_name)
            if not Path(run_path).is_dir():
                raise HTTPException(status_code=404, detail="Corte FAST no encontrado")
            cli_args = ["health", "--run-dir", run_path, "--review"]
            label = f"Revisión calidad de datos ({run_name})"
        elif action == "fast_run":
            if not _SAFE_TOKEN.match(strategy):
                raise HTTPException(status_code=400, detail="Estrategia inválida")
            cli_args = ["run", "--strategy", strategy]
            if is_offline:
                cli_args.append("--offline")
                cli_args += ["--cutoff", clean_cutoff or date.today().isoformat()]
            label = f"FAST ({strategy})" + (" offline" if is_offline else " online")
        elif action == "study_compare":
            cli_args = ["study", "compare", "--workers", "6"]
            if is_offline:
                cli_args.append("--offline")
            label = "Comparativa histórica de estrategias" + (" (offline)" if is_offline else " (online)")
        else:
            raise HTTPException(status_code=400, detail=f"Acción no soportada: {action}")

        job = job_manager.start(action=action, label=label, cli_args=cli_args)
        if request.headers.get("HX-Request"):
            if inline_banner in ("1", "true", "yes"):
                return templates.TemplateResponse(
                    request,
                    "partials/update_banner.html",
                    {"request": request, "job": job.to_dict()},
                )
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
