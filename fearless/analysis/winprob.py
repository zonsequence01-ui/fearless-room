"""Live draft win-rate estimate.

Regularised logistic regression on which champions each side picked, side,
and a team-strength term built only from earlier games (no leakage).
Evaluation is by held-out series: whole series go to train or test together.
Probabilities are Platt-scaled on a validation slice of the training series and
reported with a bootstrap interval, plus accuracy, log loss, Brier score and a
calibration curve. With ~1,700 pro games the estimate is directional, and the
UI labels it that way.
"""
from __future__ import annotations

import json
import math
import random
from collections import defaultdict

import numpy as np

from fearless.config import MODEL_PATH
from fearless.store import Store


def _team_strength_timeline(store: Store) -> dict[tuple[str, str], float]:
    """Elo-like rating before each game, keyed by (game_id, team_id)."""
    rating: dict[str, float] = defaultdict(lambda: 1500.0)
    before: dict[tuple[str, str], float] = {}
    games = sorted(store.games, key=lambda x: (x.get("date", ""), x["series_id"], x.get("game_number") or 0))
    for g in games:
        a, b = g["teams"]
        before[(g["game_id"], a["team_id"])] = rating[a["team_id"]]
        before[(g["game_id"], b["team_id"])] = rating[b["team_id"]]
        ea = 1 / (1 + 10 ** ((rating[b["team_id"]] - rating[a["team_id"]]) / 400))
        sa = 1.0 if a.get("won") else 0.0
        k = 24
        rating[a["team_id"]] += k * (sa - ea)
        rating[b["team_id"]] += k * ((1 - sa) - (1 - ea))
    store._final_rating = dict(rating)  # type: ignore[attr-defined]
    return before


class WinModel:
    def __init__(self, store: Store):
        self.store = store
        self.champs = sorted(store.champions)
        self.idx = {c: i for i, c in enumerate(self.champs)}
        self.n = len(self.champs)
        self.before = _team_strength_timeline(store)
        self.metrics: dict = {}
        self._fit()

    # features: champion picked by blue (+1) / red (-1), blue-side bias, strength diff
    def vector(self, blue_picks: list[str], red_picks: list[str], strength_diff: float = 0.0) -> np.ndarray:
        x = np.zeros(self.n + 2)
        for c in blue_picks:
            if c in self.idx:
                x[self.idx[c]] += 1
        for c in red_picks:
            if c in self.idx:
                x[self.idx[c]] -= 1
        x[self.n] = 1.0
        x[self.n + 1] = strength_diff / 400.0
        return x

    def _rows(self):
        feats, y, sid = [], [], []
        for g in self.store.games:
            blue = next((t for t in g["teams"] if t["side"] == "blue"), None)
            red = next((t for t in g["teams"] if t["side"] == "red"), None)
            if not blue or not red:
                continue
            bp = [p["champion"] for p in blue["players"] if p.get("champion")]
            rp = [p["champion"] for p in red["players"] if p.get("champion")]
            sd = self.before.get((g["game_id"], blue["team_id"]), 1500) - self.before.get((g["game_id"], red["team_id"]), 1500)
            feats.append(self.vector(bp, rp, sd))
            y.append(1.0 if blue.get("won") else 0.0)
            sid.append(g["series_id"])
        return np.array(feats), np.array(y), np.array(sid)

    def _fit(self):
        import inspect
        from sklearn.linear_model import LogisticRegression

        _use_alpha = 'alpha' in inspect.signature(LogisticRegression.__init__).parameters
        def _lr(c_val: float, max_iter: int) -> LogisticRegression:
            return LogisticRegression(alpha=1.0 / c_val, max_iter=max_iter) if _use_alpha else LogisticRegression(C=c_val, max_iter=max_iter)

        feats, y, sid = self._rows()
        series_ids = sorted(set(sid))
        rng = random.Random(11)
        rng.shuffle(series_ids)
        n_test = max(1, int(len(series_ids) * 0.2))
        n_val = max(1, int(len(series_ids) * 0.15))
        test_ids = set(series_ids[:n_test])
        val_ids = set(series_ids[n_test:n_test + n_val])
        tr = np.array([s not in test_ids and s not in val_ids for s in sid])
        va = np.array([s in val_ids for s in sid])
        te = np.array([s in test_ids for s in sid])

        best = None
        for reg in (0.03, 0.1, 0.3, 1.0):
            m = _lr(reg, 2000)
            m.fit(feats[tr], y[tr])
            p = m.predict_proba(feats[va])[:, 1]
            ll = _logloss(y[va], p)
            if best is None or ll < best[0]:
                best = (ll, reg, m)
        _, reg, _ = best
        # Platt scaling on validation predictions
        m = best[2]
        pv = np.clip(m.predict_proba(feats[va])[:, 1], 1e-6, 1 - 1e-6)
        lv = np.log(pv / (1 - pv)).reshape(-1, 1)
        platt = _lr(1e6, 1000)
        platt.fit(lv, y[va])
        self.platt_a = float(platt.coef_[0][0])
        self.platt_b = float(platt.intercept_[0])

        pt = self._apply(m.predict_proba(feats[te])[:, 1])
        yt = y[te]
        base = np.full_like(yt, y[tr].mean())
        self.metrics = {
            "C": reg,
            "train_games": int(tr.sum()),
            "validation_games": int(va.sum()),
            "test_games": int(te.sum()),
            "test_series": len(test_ids),
            "accuracy": float(((pt >= 0.5) == (yt == 1)).mean()),
            "log_loss": _logloss(yt, pt),
            "brier": float(np.mean((pt - yt) ** 2)),
            "baseline_log_loss": _logloss(yt, base),
            "baseline_accuracy": float(((base >= 0.5) == (yt == 1)).mean()),
            "calibration": _calibration(yt, pt),
            "blue_side_win_rate": float(y.mean()),
            "split": "held-out series (grouped by series id)",
        }

        # refit on everything for serving, keep Platt params from validation
        final = _lr(reg, 2000)
        final.fit(feats, y)
        self.coef = final.coef_[0]
        self.intercept = float(final.intercept_[0])

        # bootstrap over series for an uncertainty band on serving predictions
        self.boot = []
        sids = np.array(sorted(set(sid)))
        by_sid = defaultdict(list)
        for i, s in enumerate(sid):
            by_sid[s].append(i)
        brng = np.random.default_rng(3)
        for _ in range(40):
            sample = brng.choice(sids, size=len(sids), replace=True)
            rows = [i for s in sample for i in by_sid[s]]
            bm = _lr(reg, 1000)
            try:
                bm.fit(feats[rows], y[rows])
                self.boot.append((bm.coef_[0], float(bm.intercept_[0])))
            except ValueError:  # a bootstrap sample with a single class cannot be fitted
                continue

    def _apply(self, p):
        p = np.clip(p, 1e-6, 1 - 1e-6)
        z = self.platt_a * np.log(p / (1 - p)) + self.platt_b
        return 1 / (1 + np.exp(-z))

    def _prob(self, x, coef=None, intercept=None) -> float:
        coef = self.coef if coef is None else coef
        intercept = self.intercept if intercept is None else intercept
        z = float(np.dot(coef, x) + intercept)
        p = 1 / (1 + math.exp(-z))
        return float(self._apply(np.array([p]))[0])

    def strength(self, team_id: str | None) -> float:
        if not team_id:
            return 1500.0
        return getattr(self.store, "_final_rating", {}).get(team_id, 1500.0)

    def predict(self, blue_picks: list[str], red_picks: list[str], blue_team: str | None = None,
                red_team: str | None = None, use_strength: bool = True) -> dict:
        sd = (self.strength(blue_team) - self.strength(red_team)) if use_strength and blue_team and red_team else 0.0
        x = self.vector(blue_picks, red_picks, sd)
        p = self._prob(x)
        boots = sorted(self._prob(x, c, i) for c, i in self.boot) if self.boot else [p]
        lo = boots[int(0.1 * (len(boots) - 1))]
        hi = boots[int(0.9 * (len(boots) - 1))]
        contrib = []
        for c in blue_picks:
            if c in self.idx:
                contrib.append({"champion": c, "side": "blue", "weight": float(self.coef[self.idx[c]])})
        for c in red_picks:
            if c in self.idx:
                contrib.append({"champion": c, "side": "red", "weight": float(-self.coef[self.idx[c]])})
        return {"blue_win": p, "low": lo, "high": hi, "contributions": contrib,
                "picks_known": len(blue_picks) + len(red_picks)}

    def champion_weight(self, champ: str) -> float:
        return float(self.coef[self.idx[champ]]) if champ in self.idx else 0.0


def _logloss(y, p) -> float:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def _calibration(y, p, bins: int = 8) -> list[dict]:
    edges = np.linspace(0, 1, bins + 1)
    out = []
    for i in range(bins):
        m = (p >= edges[i]) & (p < edges[i + 1] if i < bins - 1 else p <= 1)
        if m.sum() == 0:
            continue
        out.append({"bin_low": float(edges[i]), "bin_high": float(edges[i + 1]), "n": int(m.sum()),
                    "mean_pred": float(p[m].mean()), "observed": float(y[m].mean())})
    return out


_model: WinModel | None = None
_model_source: str | None = None


def get_model(store: Store) -> WinModel:
    global _model, _model_source
    if _model is None or _model_source != store.source:
        _model = WinModel(store)
        _model_source = store.source
        try:
            MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
            MODEL_PATH.write_text(json.dumps(_model.metrics), encoding="utf-8")
        except OSError:
            pass
    return _model
