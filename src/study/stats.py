"""Small statistics in numpy (no scipy / scikit-learn): ranks, AUC, Spearman, L2 logistic regression."""
from typing import List, Optional, Sequence

import numpy as np


def ranks(x: np.ndarray) -> np.ndarray:
    """Average ranks (1..n) with ties sharing their mean rank."""
    x = np.asarray(x, dtype=float)
    order = np.argsort(x, kind="mergesort")
    r = np.empty(len(x), dtype=float)
    xs = x[order]
    i = 0
    while i < len(x):
        j = i
        while j + 1 < len(x) and xs[j + 1] == xs[i]:
            j += 1
        r[order[i:j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    return r


def auc(score: Sequence[float], label: Sequence[bool]) -> Optional[float]:
    """Probability that a random positive scores above a random negative (0.5 = no information).
    NaN scores are left out."""
    s, y = np.asarray(score, dtype=float), np.asarray(label, dtype=bool)
    ok = ~np.isnan(s)
    s, y = s[ok], y[ok]
    pos, neg = int(y.sum()), int((~y).sum())
    if pos == 0 or neg == 0:
        return None
    r = ranks(s)
    return float((r[y].sum() - pos * (pos + 1) / 2.0) / (pos * neg))


def stratified_auc(score: Sequence[float], label: Sequence[bool], strata: Sequence) -> Optional[float]:
    """AUC computed inside each stratum and averaged with weights pos × neg (pairs compared)."""
    s, y, g = np.asarray(score, dtype=float), np.asarray(label, dtype=bool), np.asarray(strata)
    num = den = 0.0
    for k in np.unique(g):
        m = g == k
        a = auc(s[m], y[m])
        if a is None:
            continue
        ok = ~np.isnan(s[m])
        w = float(y[m][ok].sum()) * float((~y[m][ok]).sum())
        num += a * w
        den += w
    return num / den if den else None


def spearman(a: Sequence[float], b: Sequence[float]) -> Optional[float]:
    x, y = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    ok = ~(np.isnan(x) | np.isnan(y))
    if ok.sum() < 10:
        return None
    rx, ry = ranks(x[ok]), ranks(y[ok])
    if rx.std() == 0 or ry.std() == 0:
        return None
    return float(np.corrcoef(rx, ry)[0, 1])


def logistic_fit(X: np.ndarray, y: np.ndarray, l2: float = 1.0, iters: int = 50) -> np.ndarray:
    """L2-penalized logistic regression by Newton steps; X without intercept (added here, not penalized)."""
    Xb = np.hstack([np.ones((len(X), 1)), X])
    w = np.zeros(Xb.shape[1])
    pen = np.full(Xb.shape[1], l2)
    pen[0] = 0.0
    for _ in range(iters):
        p = 1.0 / (1.0 + np.exp(-np.clip(Xb @ w, -30, 30)))
        grad = Xb.T @ (p - y) + pen * w
        H = (Xb * (p * (1 - p))[:, None]).T @ Xb + np.diag(pen)
        step = np.linalg.solve(H, grad)
        w -= step
        if np.abs(step).max() < 1e-8:
            break
    return w


def logistic_predict(w: np.ndarray, X: np.ndarray) -> np.ndarray:
    return np.hstack([np.ones((len(X), 1)), X]) @ w


def quantile_bins(x: Sequence[float], q: int) -> np.ndarray:
    """Quantile bin 1..q of each value (NaN stays NaN), by rank."""
    v = np.asarray(x, dtype=float)
    out = np.full(len(v), np.nan)
    ok = ~np.isnan(v)
    if ok.sum() == 0:
        return out
    r = ranks(v[ok])
    out[ok] = np.minimum(q, np.floor((r - 1) / ok.sum() * q) + 1)
    return out


def percentile_within(values: Sequence[float], groups: Sequence) -> np.ndarray:
    """Percentile (0-1) of each value inside its group; NaN stays NaN."""
    v, g = np.asarray(values, dtype=float), np.asarray(groups)
    out = np.full(len(v), np.nan)
    for k in np.unique(g):
        m = (g == k) & ~np.isnan(v)
        n = int(m.sum())
        if n == 1:
            out[m] = 0.5
        elif n > 1:
            out[m] = (ranks(v[m]) - 1) / (n - 1)
    return out


def mean_or_none(xs: List[float]) -> Optional[float]:
    xs = [x for x in xs if x is not None and not np.isnan(x)]
    return float(np.mean(xs)) if xs else None
