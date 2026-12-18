"""Fixed pooled/partially pooled calibration challenger, never an admission override."""

import numpy as np
from scipy.special import expit, logit
from sklearn.linear_model import LogisticRegression


class Calibrator:
    def __init__(self, method):
        if method not in ("pooled", "partial_roof"):
            raise ValueError("Unknown preregistered method")
        self.method = method

    def design(self, p, roof, positions):
        z = logit(np.clip(np.asarray(p, float), 0.01, 0.99))
        r = np.asarray(roof, float)
        roles = np.asarray(positions, str)
        cols = [z] + [(roles == v).astype(float) for v in ("RB", "WR", "TE")]
        if self.method == "partial_roof":
            cols += [0.2 * r, 0.2 * r * z]
        return np.column_stack(cols)

    def fit(self, p, y, roof, positions, games, weeks):
        games = np.asarray(games, str)
        weeks = np.asarray(weeks, str)
        y = np.asarray(y, float)
        if len(np.unique(games)) < 100 or len(np.unique(weeks)) < 8:
            raise ValueError(
                "100 independent calibration fixtures and 8 weeks required"
            )
        if not np.isfinite(p).all() or not np.isfinite(y).all():
            raise ValueError("Missing calibration observations")
        x = self.design(p, roof, positions)
        _, ix, n = np.unique(games, return_inverse=True, return_counts=True)
        weights = 1 / n[ix]
        self.model = LogisticRegression(C=0.1, max_iter=300, solver="lbfgs").fit(
            x, y, sample_weight=weights
        )
        prob = self.model.predict_proba(x)[:, 1]
        a = np.column_stack([np.ones(len(x)), x])
        variance = weights * prob * (1 - prob)
        penalty = np.diag([0.0] + [10.0] * x.shape[1])
        h = (a.T * variance) @ a + penalty + np.eye(a.shape[1]) * 1e-9
        score = a * ((weights * (y - prob))[:, None])
        clusters = np.zeros((len(n), score.shape[1]))
        np.add.at(clusters, ix, score)
        inv = np.linalg.pinv(h)
        self.covariance = inv @ (clusters.T @ clusters) @ inv
        self.effective_games = len(n)
        self.weeks = len(np.unique(weeks))
        return self

    def predict(self, p, roof, positions):
        x = self.design(p, roof, positions)
        a = np.column_stack([np.ones(len(x)), x])
        z = self.model.intercept_[0] + x @ self.model.coef_[0]
        se = np.sqrt(np.maximum(np.einsum("ij,jk,ik->i", a, self.covariance, a), 0))
        return (
            expit(z),
            expit(z - 1.959963984540054 * se),
            expit(z + 1.959963984540054 * se),
        )
