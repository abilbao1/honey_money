# Auditoría de cierre — Fase 2: Contexto macro (`src/macro/`) y análisis técnico integrado (`src/technical/`)

Fecha: 2026-11-28 · Rama: `main`

## 1. Objetivo de la fase y cumplimiento

| Subfase | Objetivo | Estado | Evidencia |
|---|---|---|---|
| **2.0** | Módulo de contexto macro y de mercado sin indicadores retardados (`federales macro [--explain]`) | **Cumplido** | `src/macro/` + `config/macro.json` (`1.1.0`) + `config/macro_prompts/`, alerta 1m/3m de crédito High Yield, titulares Finnhub en 1 petición, `5/5` tests en `tests/macro/test_macro.py`, ejecución real `2026-11-28` |
| **2.1** | Corregir todos los fallos de `tecnica` e integrarlo sin dependencias nuevas | **Cumplido** | `src/technical/` + `config/technical.json` (`1.0.0`), cero dependencias pip nuevas (`ta`, `twelvedata` y `pandas-market-calendars` sustituidas por código limpio sobre `numpy`/`pandas`/`requests`) |
| **2.2** | Conectar `src/technical/` con DEEP (`data/federales.db`), `src/macro/` y CLI único `federales technical` | **Cumplido** | `src/technical/bridge.py`, migración SQLite `SCHEMA_6` (`technical_plan`), `federales technical` en `src/cli.py`, caché local `data/cache/technical/` (Twelve Data principal + respaldo Yahoo) |
| **2.3** | Reglas deterministas de valoración, promediación, piramidación, modulación macro y capa `--explain` | **Cumplido** | `src/technical/planner.py`, `report.py`, `explain.py`, `config/technical_prompts/`, skill `deep-llm` actualizada |

## 2. Correcciones verificadas respecto al repositorio antiguo `tecnica`

1. **Beta y correlación reales frente a `SPY`:** eliminada la copia falsa `spy = df * 2` de `demo.py`. En la ejecución real con Twelve Data al `2026-11-27` (104 semanas): `FHI` beta `0,67`, `ANF` beta `1,21`, `DECK` beta `1,22`, `NVDA` beta `2,03`.
2. **Las 6 secciones vacías (`{}`) rellenas:** `trend`, `momentum`, `volatility`, `volume`, `gap_risk` y `relative_strength` producen valores verificados en todos los perfiles.
3. **Bug de ventana en `regime.py` corregido:** los cruces con SMA20 y SMA50 se calculan únicamente en las últimas `crosses_window` (20) sesiones, y se rellenan `supporting_conditions` y `contradictory_conditions`.
4. **Stubs sustituidos por lógica real:** `volatility_expansion` calcula expansión real de ATR/volatilidad realizada; `evaluate_zone_interactions` comprueba toques y reacciones reales (`CONFIRMED`/`FAILED`) y detecta zonas rotas recientes y confluencias con SMA50, SMA200 y extremos de 52 semanas.
5. **Sin dependencias externas nuevas:** `pyproject.toml` y `requirements.txt` permanecen intactos, preservando 100 % la reproducibilidad de FAST y DEEP.

## 3. Verificación con datos reales (`2026-11-28`)

### Contexto macro (`federales macro --cutoff 2026-11-28 --explain`)
- Bono EE. UU. 10A `4,85 %` (real `2,73 %`, `p99`, tipos **altos**); High Yield OAS `3,77 %` (**normal**, con **alerta por salto rápido 3m `+1,14` pts** → `review_watchlist: sí`); VIX `23,81` (**cautela**); SPY `728,32 $` bajo SMA200 (`733,34 $`, `-6,5 %`).
- Orientación suave dinero nuevo: `VALUE_INVESTING 48 %` · `MID_LARGE_COMPOUNDER 35 %` · `SMALL_CAP_ASYMMETRY 17 %`.
- Capa `--explain` verificada con 50 titulares reales de Finnhub (1 petición, validación estricta `{M:...}` y citas `N<k>` sin errores).

### Planes técnicos integrados (`federales technical --only DECK ANF FHI NVDA --cutoff 2026-11-28`)

| Empresa | Precio (`2026-11-27`) | Máx. aceptable (DEEP) | Régimen | Beta 2a | Estado del plan | Tramos / bloqueo |
|---|---:|---:|---|---:|---|---|
| `ANF` | `184,43 $` | `186,99 $` | `STRONG_UPTREND` (`EXTENDED`) | `1,21` | `WAIT_FOR_PULLBACK` | `25 % + 37,5 % + 37,5 %` en soportes bajo techo |
| `DECK` | `86,94 $` | `106,84 $` | `DOWNTREND_RALLY` (`NORMAL`) | `1,22` | `ENTER_INITIAL` | `25 %` inicial + `37,5 %` + `37,5 %` en soportes |
| `FHI` | `61,06 $` | `83,91 $` | `UPTREND` (`NORMAL`) | `0,67` | `ENTER_INITIAL` | `25 %` inicial + `37,5 %` + `37,5 %` en soportes |
| `NVDA` | `150,49 $` | `127,58 $` | `RANGE` (`NORMAL`) | `2,03` | `REQUIRE_FUNDAMENTAL_REVIEW` | **Bloqueado** por alerta nivel 2 en `deep check` (`Promediar: NO`) |

*(Todas las empresas en modo `25 %` inicial por el aviso táctico macro activo `review_watchlist`; todas las piramidaciones bloqueadas al no haber tesis en estado `reforzada`.)*

## 4. Suite de tests

- `tests/macro/test_macro.py`: **5/5** en verde.
- `tests/technical/test_technical.py`: **4/4** en verde (perfil completo + beta real, bloqueo fundamental nivel ≥ 2, techo de valoración + modo 25 % + 3 compuertas de piramidación, validador `--explain` + puente SQLite `SCHEMA_6`).
- Suite completa del repositorio (`pytest -q`): **255/255** en verde (0 fallos, sin regresión en FAST, financials ni DEEP).

## 5. Pendiente y fuera de alcance

- `data/technical/` y `data/macro/` quedan fuera de git (añadidos a `.gitignore`) y persistidos localmente (SQLite `technical_plan` + Markdown/JSON).
- El repositorio antiguo paralelo `../tecnica` ya ha quedado completamente sustituido por `src/technical/` dentro de `federales` (el usuario puede archivarlo o borrarlo cuando quiera; fuera de este repositorio git).
- La visualización unificada en Streamlit (Fase 3) leerá directamente `data/federales.db` (`analysis`, `review`, `technical_plan`) y `data/macro/`.
