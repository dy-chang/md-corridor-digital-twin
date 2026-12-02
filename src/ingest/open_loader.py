from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import PipelineConfig
from src.ingest.inrix_adapter import load_inrix_dataset
from src.ingest.mdot_detector_adapter import (
    aggregate_lane_readings_dir,
    load_mdot_inventory,
    parse_mdot_chart_incidents,
)


@dataclass
class DatasetBundle:
    links: pd.DataFrame
    sensors: pd.DataFrame
    observations: pd.DataFrame
    historical_profile: pd.DataFrame
    incidents: pd.DataFrame
    ingest_qa: dict[str, Any]


def _clean_observations(
    df: pd.DataFrame,
    interval_minutes: int,
    target_date: str | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    out = df.copy()
    out["timestamp"] = pd.to_datetime(out["timestamp"])
    if target_date:
        day_mask = out["timestamp"].dt.strftime("%Y-%m-%d") == target_date
        if day_mask.any():
            out = out.loc[day_mask].copy()

    total_rows = len(out)
    missing_speed = int(out["speed_mph"].isna().sum())
    missing_volume = int(out["volume_vph"].isna().sum()) if "volume_vph" in out else 0

    out = out.sort_values(["sensor_id", "timestamp"]).reset_index(drop=True)

    # Interpolate short gaps within each sensor (up to 2 intervals = 30 min)
    for col in ["speed_mph", "volume_vph", "travel_time_min"]:
        if col in out.columns:
            out[col] = (
                out.groupby("sensor_id")[col]
                .transform(lambda s: s.interpolate(limit=2, limit_direction="both"))
            )

    # Flag implausible readings (speed <= 2 mph or > 85 mph)
    invalid_speed = int(((out["speed_mph"] <= 2.0) | (out["speed_mph"] > 85.0)).sum())
    out["speed_mph"] = out["speed_mph"].clip(lower=3.0, upper=80.0)
    if "volume_vph" in out.columns:
        out["volume_vph"] = out["volume_vph"].clip(lower=0.0)

    out["interval_idx"] = (
        (out["timestamp"].dt.hour * 60 + out["timestamp"].dt.minute) // interval_minutes
    )

    qa = {
        "rows_loaded": total_rows,
        "sensors_observed": int(out["sensor_id"].nunique()),
        "missing_speed_imputed": missing_speed,
        "missing_volume_imputed": missing_volume,
        "invalid_speed_clipped": invalid_speed,
        "completeness_pct": round(
            100.0 * (1.0 - missing_speed / max(total_rows, 1)), 2
        ),
    }
    return out, qa


def load_scenario_data(cfg: PipelineConfig) -> DatasetBundle:
    links = pd.read_csv(cfg.data.links_path)

    if cfg.data.source == "inrix_local":
        sensors, raw_obs, raw_hist, incidents = load_inrix_dataset(
            sensors_path=cfg.data.sensors_path,
            observations_path=cfg.data.observations_path,
            historical_profile_path=cfg.data.historical_profile_path,
            incidents_path=cfg.data.incidents_path,
            interval_minutes=cfg.scenario.interval_minutes,
            min_confidence_score=cfg.data.min_confidence_score,
        )
    elif cfg.data.source == "mdot_detector_local":
        sensors = load_mdot_inventory(
            cfg.data.sensors_path,
            zone_ids=list(cfg.data.zone_ids) if cfg.data.zone_ids else None,
        )
        zone_map = {"103007": "103006"}
        raw_obs = aggregate_lane_readings_dir(
            cfg.data.observations_path,
            target_dates=[cfg.scenario.date],
            zone_group_map=zone_map,
            interval_minutes=cfg.scenario.interval_minutes,
        )
        base_dates = list(cfg.data.baseline_dates) if cfg.data.baseline_dates else [cfg.scenario.date]
        raw_hist = aggregate_lane_readings_dir(
            cfg.data.historical_profile_path,
            target_dates=base_dates,
            zone_group_map=zone_map,
            interval_minutes=cfg.scenario.interval_minutes,
        )
        # Reindex target day to complete 96-interval grid per sensor, filling sensor outages from historical profile
        full_ts = pd.date_range(f"{cfg.scenario.date} 00:00:00", periods=96, freq=f"{cfg.scenario.interval_minutes}min")
        grid = pd.MultiIndex.from_product(
            [sorted(sensors["sensor_id"].unique()), full_ts], names=["sensor_id", "timestamp"]
        ).to_frame(index=False)
        raw_obs = grid.merge(raw_obs, on=["sensor_id", "timestamp"], how="left")
        hist_avg = raw_hist.copy()
        hist_avg["interval_idx"] = (
            hist_avg["timestamp"].dt.hour * 60 + hist_avg["timestamp"].dt.minute
        ) // cfg.scenario.interval_minutes
        hist_avg = hist_avg.groupby(["sensor_id", "interval_idx"], as_index=False).agg(
            hist_speed=("speed_mph", "mean"),
            hist_vol=("volume_vph", "mean"),
        )
        raw_obs["interval_idx"] = (
            raw_obs["timestamp"].dt.hour * 60 + raw_obs["timestamp"].dt.minute
        ) // cfg.scenario.interval_minutes
        raw_obs = raw_obs.merge(hist_avg, on=["sensor_id", "interval_idx"], how="left")
        raw_obs["speed_mph"] = raw_obs["speed_mph"].fillna(raw_obs["hist_speed"]).fillna(60.0)
        raw_obs["volume_vph"] = raw_obs["volume_vph"].fillna(raw_obs["hist_vol"]).fillna(2500.0)
        raw_obs["travel_time_min"] = np.nan
        raw_hist["travel_time_min"] = np.nan
        raw_obs = raw_obs[["sensor_id", "timestamp", "speed_mph", "volume_vph", "travel_time_min"]]

        incidents = parse_mdot_chart_incidents(
            cfg.data.incidents_path,
            target_date=cfg.scenario.date,
            road_filter="I-695",
            location_keyword_to_link={
                "CHARLES": "I695_OL_02_YORK",
                "YORK": "I695_OL_02_YORK",
                "DULANEY": "I695_OL_01_DULANEY",
                "FALLS": "I695_OL_04_FALLS",
            },
        )
    else:
        sensors = pd.read_csv(cfg.data.sensors_path)
        raw_obs = pd.read_csv(cfg.data.observations_path)
        raw_hist = pd.read_csv(cfg.data.historical_profile_path)
        incidents = (
            pd.read_csv(cfg.data.incidents_path)
            if Path(cfg.data.incidents_path).exists()
            else pd.DataFrame(
                columns=[
                    "incident_id",
                    "date",
                    "link_id",
                    "start_time",
                    "end_time",
                    "lanes_closed",
                    "severity",
                    "description",
                ]
            )
        )

    observations, qa = _clean_observations(
        raw_obs,
        interval_minutes=cfg.scenario.interval_minutes,
        target_date=cfg.scenario.date,
    )
    historical_profile, _ = _clean_observations(
        raw_hist,
        interval_minutes=cfg.scenario.interval_minutes,
        target_date=None,
    )

    # Filter incidents to scenario date
    if not incidents.empty and "date" in incidents.columns:
        incidents = incidents[incidents["date"].astype(str) == cfg.scenario.date].copy()
    if not incidents.empty:
        incidents["start_time"] = pd.to_datetime(incidents["start_time"])
        incidents["end_time"] = pd.to_datetime(incidents["end_time"])

    return DatasetBundle(
        links=links,
        sensors=sensors,
        observations=observations,
        historical_profile=historical_profile,
        incidents=incidents,
        ingest_qa=qa,
    )
