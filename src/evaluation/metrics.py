from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd


def compute_geh(obs_vph: np.ndarray, sim_vph: np.ndarray) -> np.ndarray:
    """FHWA/DOT standard GEH statistic for hourly traffic volumes."""
    obs = np.asarray(obs_vph, dtype=float)
    sim = np.asarray(sim_vph, dtype=float)
    denom = np.maximum(1e-6, 0.5 * (obs + sim))
    return np.sqrt(((sim - obs) ** 2) / denom)


def compute_regression_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    baseline_rmse: float | None = None,
) -> dict[str, float]:
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    mask = np.isfinite(yt) & np.isfinite(yp)
    yt, yp = yt[mask], yp[mask]
    if len(yt) == 0:
        return {"mae": 0.0, "rmse": 0.0, "mape_pct": 0.0, "skill_vs_persistence_pct": 0.0}

    err = yp - yt
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(err**2)))
    mape = float(np.mean(np.abs(err) / np.maximum(np.abs(yt), 1e-6)) * 100.0)

    skill = 0.0
    if baseline_rmse is not None and baseline_rmse > 1e-9:
        skill = float((1.0 - rmse / baseline_rmse) * 100.0)

    return {
        "mae": round(mae, 3),
        "rmse": round(rmse, 3),
        "mape_pct": round(mape, 2),
        "skill_vs_persistence_pct": round(skill, 2),
    }


def compute_congestion_timing(
    timestamps: pd.Series,
    obs_tt: np.ndarray,
    pred_tt: np.ndarray,
    free_flow_tt: float,
    speed_ratio_threshold: float = 0.70,
    window_start_hour: int = 12,
) -> dict[str, Any]:
    """Evaluate congestion onset and dissipation timing error (minutes).

    A corridor is classified as congested when travel time exceeds
    `free_flow_tt / speed_ratio_threshold` (equivalent to speed < threshold * free_flow_speed).
    """
    tt_threshold = free_flow_tt / max(speed_ratio_threshold, 0.1)
    ts = pd.to_datetime(timestamps).reset_index(drop=True)
    obs = np.asarray(obs_tt, dtype=float)
    pred = np.asarray(pred_tt, dtype=float)

    mask = ts.dt.hour >= window_start_hour
    ts_w = ts[mask].reset_index(drop=True)
    obs_w = obs[mask]
    pred_w = pred[mask]

    obs_idx = np.where(obs_w >= tt_threshold)[0]
    pred_idx = np.where(pred_w >= tt_threshold)[0]

    if len(obs_idx) == 0:
        return {
            "congested_observed": False,
            "obs_onset": None,
            "pred_onset": None,
            "onset_error_min": None,
            "obs_dissipation": None,
            "pred_dissipation": None,
            "dissipation_error_min": None,
        }

    obs_onset = ts_w.iloc[int(obs_idx[0])]
    obs_diss = ts_w.iloc[int(obs_idx[-1])]

    if len(pred_idx) == 0:
        return {
            "congested_observed": True,
            "obs_onset": obs_onset.strftime("%H:%M"),
            "pred_onset": None,
            "onset_error_min": None,
            "obs_dissipation": obs_diss.strftime("%H:%M"),
            "pred_dissipation": None,
            "dissipation_error_min": None,
        }

    pred_onset = ts_w.iloc[int(pred_idx[0])]
    pred_diss = ts_w.iloc[int(pred_idx[-1])]

    onset_err = float((pred_onset - obs_onset).total_seconds() / 60.0)
    diss_err = float((pred_diss - obs_diss).total_seconds() / 60.0)

    return {
        "congested_observed": True,
        "obs_onset": obs_onset.strftime("%H:%M"),
        "pred_onset": pred_onset.strftime("%H:%M"),
        "onset_error_min": round(onset_err, 1),
        "obs_dissipation": obs_diss.strftime("%H:%M"),
        "pred_dissipation": pred_diss.strftime("%H:%M"),
        "dissipation_error_min": round(diss_err, 1),
    }
