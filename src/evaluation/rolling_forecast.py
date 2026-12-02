from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import numpy as np
import pandas as pd

from src.evaluation.metrics import (
    compute_congestion_timing,
    compute_geh,
    compute_regression_metrics,
)


@dataclass
class EvaluationOutput:
    corridor_timeseries: pd.DataFrame
    forecast_table: pd.DataFrame
    summary: dict[str, Any]


def run_rolling_forecast_eval(
    links: pd.DataFrame,
    matched_obs: pd.DataFrame,
    matched_hist: pd.DataFrame,
    sim_df: pd.DataFrame,
    interval_minutes: int = 15,
    forecast_horizon_minutes: int = 30,
    congestion_speed_ratio_threshold: float = 0.70,
) -> EvaluationOutput:
    """Replay 15-minute observations sequentially and evaluate 30-minute ahead forecasts.

    Strict causal rule: forecasts targeting timestamp `t + h` only use observed values
    available at or before `t`.
    """
    horizon_steps = max(1, forecast_horizon_minutes // interval_minutes)

    # Aggregate link-level observations and simulation to corridor-level travel times & volumes
    obs_link = matched_obs.merge(
        links[["link_id", "corridor", "corridor_role", "length_miles", "free_flow_mph"]],
        on="link_id",
        how="inner",
    )
    obs_link["free_flow_tt_min"] = (obs_link["length_miles"] / obs_link["free_flow_mph"]) * 60.0
    if "travel_time_min" not in obs_link.columns or obs_link["travel_time_min"].isna().all():
        obs_link["travel_time_min"] = (obs_link["length_miles"] / obs_link["speed_mph"]) * 60.0

    # Historical average profile by interval_idx and link_id (average across days first, then sum links per corridor)
    hist_link = matched_hist.merge(
        links[["link_id", "corridor", "length_miles", "free_flow_mph"]],
        on="link_id",
        how="inner",
    )
    if "travel_time_min" not in hist_link.columns or hist_link["travel_time_min"].isna().all():
        hist_link["travel_time_min"] = (hist_link["length_miles"] / hist_link["speed_mph"]) * 60.0
    hist_link_mean = (
        hist_link.groupby(["corridor", "link_id", "interval_idx"], as_index=False)
        .agg(mean_link_tt_min=("travel_time_min", "mean"))
    )
    hist_corridor = (
        hist_link_mean.groupby(["corridor", "interval_idx"], as_index=False)
        .agg(hist_tt_min=("mean_link_tt_min", "sum"))
    )

    obs_corridor = (
        obs_link.groupby(["corridor", "corridor_role", "timestamp", "interval_idx"], as_index=False)
        .agg(
            obs_tt_min=("travel_time_min", "sum"),
            obs_volume_vph=("volume_vph", "mean"),
            free_flow_tt_min=("free_flow_tt_min", "sum"),
        )
    )
    sim_corridor = (
        sim_df.groupby(["corridor", "timestamp"], as_index=False)
        .agg(
            sim_tt_min=("sim_travel_time_min", "sum"),
            sim_volume_vph=("sim_volume_vph", "mean"),
            diversion_frac=("diversion_frac", "mean"),
        )
    )

    merged = (
        obs_corridor.merge(sim_corridor, on=["corridor", "timestamp"], how="inner")
        .merge(hist_corridor, on=["corridor", "interval_idx"], how="left")
        .sort_values(["corridor", "timestamp"])
        .reset_index(drop=True)
    )
    merged["hist_tt_min"] = merged["hist_tt_min"].fillna(merged["free_flow_tt_min"])

    # Calibration metrics (Observed vs Digital Twin across all intervals)
    geh_vals = compute_geh(merged["obs_volume_vph"].to_numpy(), merged["sim_volume_vph"].to_numpy())
    calibration_summary = {
        "mean_geh": round(float(np.mean(geh_vals)), 2),
        "pct_geh_under_5": round(float(np.mean(geh_vals < 5.0) * 100.0), 1),
        "corridor_tt_metrics": compute_regression_metrics(
            merged["obs_tt_min"].to_numpy(),
            merged["sim_tt_min"].to_numpy(),
        ),
    }

    # Causal rolling forecast replay (predicting target_ts = issue_ts + horizon_steps)
    forecast_rows = []
    phi_ar1 = 0.72
    gamma_twin = 0.55

    for corridor, grp in merged.groupby("corridor", sort=False):
        grp = grp.sort_values("timestamp").reset_index(drop=True)
        n = len(grp)
        for t in range(0, n - horizon_steps):
            target_idx = t + horizon_steps
            obs_t = float(grp.loc[t, "obs_tt_min"])
            hist_t = float(grp.loc[t, "hist_tt_min"])
            sim_t = float(grp.loc[t, "sim_tt_min"])

            obs_target = float(grp.loc[target_idx, "obs_tt_min"])
            hist_target = float(grp.loc[target_idx, "hist_tt_min"])
            sim_target = float(grp.loc[target_idx, "sim_tt_min"])
            ff_tt = float(grp.loc[target_idx, "free_flow_tt_min"])

            # 1. Persistence baseline: current state holds constant
            pred_persistence = obs_t
            # 2. Historical profile + AR(1) residual decay
            pred_hist_ar1 = max(ff_tt * 0.9, hist_target + (phi_ar1**horizon_steps) * (obs_t - hist_t))
            # 3. Digital Twin Hybrid: physical twin forecast assimilated with live residual at time t
            pred_twin_hybrid = max(ff_tt * 0.9, sim_target + (gamma_twin**horizon_steps) * (obs_t - sim_t))

            forecast_rows.append(
                {
                    "corridor": corridor,
                    "corridor_role": grp.loc[target_idx, "corridor_role"],
                    "issue_timestamp": grp.loc[t, "timestamp"],
                    "target_timestamp": grp.loc[target_idx, "timestamp"],
                    "horizon_min": forecast_horizon_minutes,
                    "free_flow_tt_min": round(ff_tt, 3),
                    "obs_tt_min": round(obs_target, 3),
                    "pred_persistence_min": round(pred_persistence, 3),
                    "pred_hist_ar1_min": round(pred_hist_ar1, 3),
                    "pred_twin_hybrid_min": round(pred_twin_hybrid, 3),
                }
            )

    forecast_df = pd.DataFrame(forecast_rows)

    # Compute per-corridor & overall forecast verification metrics + congestion timing
    per_corridor_eval: dict[str, Any] = {}
    for corridor, grp in forecast_df.groupby("corridor", sort=False):
        y_true = grp["obs_tt_min"].to_numpy()
        p_pers = grp["pred_persistence_min"].to_numpy()
        p_ar1 = grp["pred_hist_ar1_min"].to_numpy()
        p_twin = grp["pred_twin_hybrid_min"].to_numpy()

        m_pers = compute_regression_metrics(y_true, p_pers)
        m_ar1 = compute_regression_metrics(y_true, p_ar1, baseline_rmse=m_pers["rmse"])
        m_twin = compute_regression_metrics(y_true, p_twin, baseline_rmse=m_pers["rmse"])

        ff_tt = float(grp["free_flow_tt_min"].iloc[0])
        timing_twin = compute_congestion_timing(
            grp["target_timestamp"],
            y_true,
            p_twin,
            free_flow_tt=ff_tt,
            speed_ratio_threshold=congestion_speed_ratio_threshold,
        )
        timing_pers = compute_congestion_timing(
            grp["target_timestamp"],
            y_true,
            p_pers,
            free_flow_tt=ff_tt,
            speed_ratio_threshold=congestion_speed_ratio_threshold,
        )

        per_corridor_eval[str(corridor)] = {
            "corridor_role": str(grp["corridor_role"].iloc[0]),
            "persistence": m_pers,
            "hist_ar1": m_ar1,
            "twin_hybrid": m_twin,
            "congestion_timing_twin": timing_twin,
            "congestion_timing_persistence": timing_pers,
        }

    overall_pers = compute_regression_metrics(
        forecast_df["obs_tt_min"].to_numpy(),
        forecast_df["pred_persistence_min"].to_numpy(),
    )
    overall_ar1 = compute_regression_metrics(
        forecast_df["obs_tt_min"].to_numpy(),
        forecast_df["pred_hist_ar1_min"].to_numpy(),
        baseline_rmse=overall_pers["rmse"],
    )
    overall_twin = compute_regression_metrics(
        forecast_df["obs_tt_min"].to_numpy(),
        forecast_df["pred_twin_hybrid_min"].to_numpy(),
        baseline_rmse=overall_pers["rmse"],
    )

    summary = {
        "calibration": calibration_summary,
        "forecast_horizon_minutes": forecast_horizon_minutes,
        "overall_forecast": {
            "persistence": overall_pers,
            "hist_ar1": overall_ar1,
            "twin_hybrid": overall_twin,
        },
        "by_corridor": per_corridor_eval,
    }

    return EvaluationOutput(
        corridor_timeseries=merged,
        forecast_table=forecast_df,
        summary=summary,
    )
