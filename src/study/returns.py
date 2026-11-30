"""Price checks of a study: do the labels and the variables translate into returns, and which quality /
valuation / filter proposals give the best portfolios (config "portfolio_test")?

Portfolios: at each cohort date, the top N of the population by the proposal's score, equal weights, held one
year and rebalanced (the 1-year total returns of the panel). The score is the one a FAST pillar computes on
percentiles: each variable is its percentile inside the cohort's population (inverted when lower is better),
a pillar is the mean of its variables with data (a missing one gives its weight to the others), the quality
is the weighted mean of the pillars, and with a valuation the combined score is Q^a × V^(1-a) as in
src/scoring/selection.py. Only companies with a price history can be bought (they still trade today): the
level of the returns is biased upwards, the comparison between proposals much less.
"""
import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from src.study import stats as S
from src.study.analysis import _f, label


# ---------------------------------------------------------------------------
# Scores
# ---------------------------------------------------------------------------

def _pct(df: pd.DataFrame, var: str, sign: str) -> np.ndarray:
    col = f"pct:{var}"
    x = df[col].values.astype(float) if col in df else S.percentile_within(df[var].astype(float).values, df["t0"].values)
    return 1.0 - x if sign == "-" else x


def quality_score(df: pd.DataFrame, proposal: Dict[str, Any]) -> np.ndarray:
    num = np.zeros(len(df))
    den = np.zeros(len(df))
    for pillar in proposal["pillars"].values():
        cols = np.column_stack([_pct(df, v, s) for v, s in pillar["variables"].items()])
        with np.errstate(invalid="ignore"):
            p = np.nanmean(np.where(np.isnan(cols), np.nan, cols), axis=1)
        ok = ~np.isnan(p)
        num[ok] += pillar["weight"] * p[ok]
        den[ok] += pillar["weight"]
    out = np.full(len(df), np.nan)
    has = den > 0
    out[has] = num[has] / den[has]
    return out


def combined(q: np.ndarray, v: Optional[np.ndarray], a: float) -> np.ndarray:
    if v is None or a >= 1.0:
        return q
    return np.power(np.clip(q, 0, None), a) * np.power(np.clip(v, 0, None), 1.0 - a)


# ---------------------------------------------------------------------------
# Portfolios
# ---------------------------------------------------------------------------

def portfolio(df: pd.DataFrame, score: np.ndarray, top_n: int, cohorts: List[str]) -> Dict[str, Any]:
    """Yearly returns of the top N (priced, with a 1-year return) against the SPY."""
    d = df.assign(_s=score)
    years = []
    picks = []
    for t0 in cohorts:
        g = d[(d["t0"] == t0) & d["_s"].notna() & d["ret_1y"].notna()]
        if len(g) < top_n:
            continue
        top = g.nlargest(top_n, "_s")
        port = float(top["ret_1y"].mean())
        spy = float((top["ret_1y"] - top["excess_1y"]).iloc[0])
        years.append((t0, port, spy))
        picks.append(top)
    if not years:
        return {}
    p = np.array([y[1] for y in years])
    s = np.array([y[2] for y in years])
    n = len(years)
    cagr_p, cagr_s = np.prod(1 + p) ** (1 / n) - 1, np.prod(1 + s) ** (1 / n) - 1
    allp = pd.concat(picks)
    return {"years": years, "cagr": cagr_p, "spy": cagr_s, "excess": cagr_p - cagr_s,
            "beat": float(np.mean(p > s)), "worst": float((p - s).min()), "n_years": n,
            "picks": allp}


def _cohorts_with_1y(df: pd.DataFrame) -> List[str]:
    return sorted(df.loc[df["ret_1y"].notna(), "t0"].unique())


def _row(name: str, r: Dict[str, Any], sub: Dict[str, Any], comp: Optional[float]) -> str:
    if not r:
        return f"| {name} | — | — | — | — | — | — | — |"
    return (f"| {name} | {_f(r['cagr'], 1, True)} | {_f(r['excess'], 1, True)} | {_f(r['beat'], 0, True)} | "
            f"{_f(r['worst'], 1, True)} | {_f(sub.get('excess') if sub else None, 1, True)} | {_f(comp, 0, True)} | "
            f"{_f(r['picks']['excess_5y'].median() if 'excess_5y' in r['picks'] else None, 1, True)} |")


HEADER = ["| Propuesta | Rentab. anual cartera | Frente al SPY | Años que gana | Peor año vs SPY | Frente al SPY 2017+ | % compounders elegidas | Mediana exceso 5a de las elegidas |",
          "|---|---:|---:|---:|---:|---:|---:|---:|"]


def _evaluate(df, score, top_n, cohorts, test, y_comp) -> Tuple[Dict, Dict, Optional[float]]:
    r = portfolio(df, score, top_n, cohorts)
    sub = portfolio(df, score, top_n, [c for c in cohorts if c in test])
    comp = None
    if r:
        idx = r["picks"].index
        yy = y_comp.loc[idx].dropna()
        comp = float(yy.astype(bool).mean()) if len(yy) else None
    return r, sub, comp


# ---------------------------------------------------------------------------
# Report section
# ---------------------------------------------------------------------------

def section(cfg: Dict[str, Any], panel: pd.DataFrame, pop: pd.DataFrame) -> List[str]:
    pt = cfg["portfolio_test"]
    h = cfg["cohorts"]["primary_horizon_years"]
    labels = cfg["outcomes"]["labels"]
    test = cfg["cohorts"]["test"]
    L: List[str] = ["\n## 7. Comprobación con precios\n"]
    priced = pop["ret_1y"].notna()
    L.append(f"Observaciones de la población con precio a 1 año: {int(priced.sum())} de {len(pop)} "
             f"({_f(priced.mean(), 0, True)}); el resto son empresas que ya no cotizan (sesgo de supervivencia: el nivel "
             "de las rentabilidades sale optimista; la comparación entre propuestas, mucho menos). Rentabilidades "
             "totales con dividendos; SPY en el mismo periodo.\n")

    # 7.1 labels against returns
    L.append("### 7.1. ¿Los compounders de la etiqueta rinden más en bolsa?\n")
    L.append("| Definición | Con la etiqueta: exceso anual 5a (mediana) | Sin ella | Nº con / sin | Exceso anual 3a con / sin |")
    L.append("|---|---:|---:|---:|---:|")
    for k, spec in labels.items():
        y = label(pop, h, spec)
        m = y.notna() & pop["excess_5y"].notna()
        yes, no = pop.loc[m & (y == True), "excess_5y"], pop.loc[m & (y == False), "excess_5y"]  # noqa: E712
        m3 = y.notna() & pop["excess_3y"].notna()
        y3, n3 = pop.loc[m3 & (y == True), "excess_3y"], pop.loc[m3 & (y == False), "excess_3y"]  # noqa: E712
        L.append(f"| {spec['label']} | {_f(yes.median(), 1, True)} | {_f(no.median(), 1, True)} | {len(yes)} / {len(no)} | "
                 f"{_f(y3.median(), 1, True)} / {_f(n3.median(), 1, True)} |")

    # 7.2 variables against later returns
    L.append("\n### 7.2. Cada variable frente a la rentabilidad posterior (frente al SPY)\n")
    L.append("Correlación de rangos media por cohorte entre el percentil de la variable y el exceso anual a 1 y 5 años, "
             "y exceso medio a 1 año del quintil alto menos el bajo.\n")
    L.append("| Variable | Grupo | Hip. | Corr. 1a | Corr. 5a | Q5 − Q1 a 1a | Cohortes con corr. 1a del signo de la hipótesis |")
    L.append("|---|---|:-:|---:|---:|---:|:-:|")
    rows = []
    for v, meta in cfg["variables"]["items"].items():
        if f"pct:{v}" not in pop:
            continue
        x = pop[f"pct:{v}"].values.astype(float)
        ic1, ic5, agree = [], [], 0
        n_c = 0
        for t0, g in pop.groupby("t0"):
            xi = g[f"pct:{v}"].values.astype(float)
            a = S.spearman(xi, g["excess_1y"].values.astype(float))
            b = S.spearman(xi, g["excess_5y"].values.astype(float))
            if a is not None:
                ic1.append(a)
                n_c += 1
                if (a > 0) == (meta.get("hypothesis", "+") == "+"):
                    agree += 1
            if b is not None:
                ic5.append(b)
        bins = S.quantile_bins(x, 5)
        e = pop["excess_1y"].values.astype(float)
        hi, lo = np.nanmean(e[bins == 5]) if (bins == 5).any() else np.nan, np.nanmean(e[bins == 1]) if (bins == 1).any() else np.nan
        rows.append((v, meta, S.mean_or_none(ic1), S.mean_or_none(ic5), hi - lo, agree, n_c))
    rows.sort(key=lambda r: -abs(r[2] or 0))
    for v, meta, a, b, spread, agree, n_c in rows:
        L.append(f"| `{v}` | {meta['group']} | {meta.get('hypothesis', '')} | {_f(a)} | {_f(b)} | {_f(spread, 1, True)} | {agree}/{n_c} |")

    # 7.3 portfolios
    y_comp = label(pop, h, labels[cfg["outcomes"]["primary_label"]])
    cohorts = _cohorts_with_1y(pop)
    L.append(f"\n### 7.3. Carteras: top {pt['top_n']} con rebalanceo anual ({cohorts[0][:4]}–{cohorts[-1][:4]}, {len(cohorts)} años)\n")
    L.append("Cada fila: rentabilidad anual compuesta de la cartera, frente al SPY, años que lo bate, peor año relativo, "
             "frente al SPY solo en las cohortes de prueba, porcentaje de elegidas que acabaron siendo compounders y "
             "exceso anual mediano a 5 años de las elegidas.\n")
    L.append("**a) Propuestas de calidad (sin precio):**\n")
    L += HEADER
    qscores = {}
    for name, prop in pt["quality_proposals"].items():
        q = quality_score(pop, prop)
        qscores[name] = q
        r, sub, comp = _evaluate(pop, q, pt["top_n"], cohorts, test, y_comp)
        L.append(_row(f"{name}: {prop['label']}", r, sub, comp))
    base = pt["base_proposal"]
    q = qscores[base]
    L.append(f"\n**b) Valoración sobre `{base}` (combinada Q^a × V^(1−a); V = percentil de la variable de precio):**\n")
    L += HEADER
    for vname in pt["valuations"]:
        v = _pct(pop, vname, "+")
        for a in pt["quality_exponents"]:
            r, sub, comp = _evaluate(pop, combined(q, v, a), pt["top_n"], cohorts, test, y_comp)
            L.append(_row(f"`{vname}`, a = {a}", r, sub, comp))
    L.append("\n**c) Solo precio (referencia):**\n")
    L += HEADER
    for vname in pt["valuations"]:
        r, sub, comp = _evaluate(pop, _pct(pop, vname, "+"), pt["top_n"], cohorts, test, y_comp)
        L.append(_row(f"`{vname}`", r, sub, comp))
    return L


def gate_section(cfg: Dict[str, Any], panel: pd.DataFrame, add_pct) -> List[str]:
    """Same best proposal over different filter thresholds (population = universe restricted by the gate)."""
    pt = cfg["portfolio_test"]
    h = cfg["cohorts"]["primary_horizon_years"]
    test = cfg["cohorts"]["test"]
    prop = pt["quality_proposals"][pt["base_proposal"]]
    L = ["\n**d) Filtro previo (población) con la propuesta base y la valoración elegida:**\n"] + HEADER
    variables = [v for v in cfg["variables"]["items"] if v in panel.columns]
    for name, g in pt["gates"].items():
        pop = panel if g is None else panel[panel[g["variable"]] >= g["min"]]
        pop = add_pct(pop.copy(), variables)
        q = quality_score(pop, prop)
        v = _pct(pop, pt["base_valuation"]["variable"], "+")
        sc = combined(q, v, pt["base_valuation"]["exponent"])
        y_comp = label(pop, h, cfg["outcomes"]["labels"][cfg["outcomes"]["primary_label"]])
        r, sub, comp = _evaluate(pop, sc, pt["top_n"], _cohorts_with_1y(pop), test, y_comp)
        L.append(_row(f"{name} ({len(pop)} obs.)", r, sub, comp))
    return L
