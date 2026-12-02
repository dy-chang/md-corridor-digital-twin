from __future__ import annotations

import argparse
from pathlib import Path
import pandas as pd

from src.config import load_config
from src.ingest import load_scenario_data
from src.matching import match_sensors_to_links
from src.simulation import export_sumo_scenario, run_corridor_twin
from src.evaluation import run_rolling_forecast_eval
from src.reporting import build_reports


def _build_baseline_demand(
    matched_hist: pd.DataFrame,
    target_timestamps: pd.Series,
    links: pd.DataFrame,
) -> pd.DataFrame:
    """Create 15-minute baseline demand per link aligned to the scenario date."""
    hist_vol = (
        matched_hist.groupby(["link_id", "interval_idx"], as_index=False)
        .agg(base_volume_vph=("volume_vph", "mean"))
    )
    ts_df = pd.DataFrame({"timestamp": pd.to_datetime(sorted(target_timestamps.unique()))})
    ts_df["interval_idx"] = (ts_df["timestamp"].dt.hour * 60 + ts_df["timestamp"].dt.minute) // 15

    grid = links[["link_id", "capacity_vph"]].merge(ts_df, how="cross")
    grid = grid.merge(hist_vol, on=["link_id", "interval_idx"], how="left")
    grid["base_volume_vph"] = grid["base_volume_vph"].fillna(grid["capacity_vph"] * 0.45)
    return grid[["link_id", "timestamp", "base_volume_vph"]]


def run_pipeline(config_path: str | Path) -> dict[str, Path]:
    cfg = load_config(config_path)
    bundle = load_scenario_data(cfg)

    match_res = match_sensors_to_links(
        sensors=bundle.sensors,
        links=bundle.links,
        max_distance_meters=cfg.matching.max_distance_meters,
        max_bearing_diff_deg=cfg.matching.max_bearing_diff_deg,
    )

    sensor_to_link = match_res.matched_sensors[["sensor_id", "link_id"]]
    matched_obs = bundle.observations.merge(sensor_to_link, on="sensor_id", how="inner")
    matched_hist = bundle.historical_profile.merge(sensor_to_link, on="sensor_id", how="inner")

    # Fill travel_time_min if not present (e.g. from INRIX speed-only extracts)
    link_len = bundle.links[["link_id", "length_miles"]]
    for df in (matched_obs, matched_hist):
        if "travel_time_min" not in df.columns or df["travel_time_min"].isna().any():
            tmp = df.merge(link_len, on="link_id", how="left")
            computed = (tmp["length_miles"] / tmp["speed_mph"].clip(lower=3.0)) * 60.0
            df["travel_time_min"] = df["travel_time_min"].fillna(computed)

    baseline_demand = _build_baseline_demand(
        matched_hist=matched_hist,
        target_timestamps=matched_obs["timestamp"],
        links=bundle.links,
    )

    sim_df = run_corridor_twin(
        links=bundle.links,
        baseline_demand=baseline_demand,
        incidents=bundle.incidents,
        sim_cfg=cfg.simulation,
        interval_minutes=cfg.scenario.interval_minutes,
    )

    eval_out = run_rolling_forecast_eval(
        links=bundle.links,
        matched_obs=matched_obs,
        matched_hist=matched_hist,
        sim_df=sim_df,
        interval_minutes=cfg.scenario.interval_minutes,
        forecast_horizon_minutes=cfg.scenario.forecast_horizon_minutes,
        congestion_speed_ratio_threshold=cfg.simulation.congestion_speed_ratio_threshold,
    )

    artifacts = build_reports(
        cfg=cfg,
        ingest_qa=bundle.ingest_qa,
        matching_qa=match_res.qa_summary,
        eval_out=eval_out,
        incidents=bundle.incidents,
    )

    # Save matched & unmatched sensor QA CSVs
    match_res.matched_sensors.to_csv(cfg.output_dir / "matched_sensors.csv", index=False)
    match_res.unmatched_sensors.to_csv(cfg.output_dir / "unmatched_sensors.csv", index=False)

    ov = eval_out.summary["overall_forecast"]
    print(f"[{cfg.scenario.name}] Completed validation for {cfg.scenario.date}")
    print(
        f"  Matched sensors: {match_res.qa_summary['matched_sensors']}/{match_res.qa_summary['total_sensors']} "
        f"(mean snap {match_res.qa_summary['mean_snap_distance_m']}m)"
    )
    print(
        f"  30-min Forecast RMSE: Persistence={ov['persistence']['rmse']} min | "
        f"Hist+AR(1)={ov['hist_ar1']['rmse']} min | "
        f"Digital Twin={ov['twin_hybrid']['rmse']} min "
        f"(Skill: +{ov['twin_hybrid']['skill_vs_persistence_pct']}%)"
    )
    print(f"  Report written to: {artifacts['report_md']}")
    return artifacts


def run_sumo_export(config_path: str | Path) -> Path:
    cfg = load_config(config_path)
    bundle = load_scenario_data(cfg)
    match_res = match_sensors_to_links(
        sensors=bundle.sensors,
        links=bundle.links,
        max_distance_meters=cfg.matching.max_distance_meters,
        max_bearing_diff_deg=cfg.matching.max_bearing_diff_deg,
    )
    sensor_to_link = match_res.matched_sensors[["sensor_id", "link_id"]]
    matched_obs = bundle.observations.merge(sensor_to_link, on="sensor_id", how="inner")
    matched_hist = bundle.historical_profile.merge(sensor_to_link, on="sensor_id", how="inner")
    baseline_demand = _build_baseline_demand(matched_hist, matched_obs["timestamp"], bundle.links)

    sumo_dir = export_sumo_scenario(
        links=bundle.links,
        baseline_demand=baseline_demand,
        incidents=bundle.incidents,
        out_dir=cfg.output_dir,
        interval_minutes=cfg.scenario.interval_minutes,
    )
    print(f"[{cfg.scenario.name}] Exported SUMO XML scenario files to: {sumo_dir}")
    return sumo_dir


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Maryland Corridor Operational Digital Twin & Traffic Forecast Verification CLI"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Run full matching, simulation, rolling forecast, and report pipeline")
    p_run.add_argument("--config", required=True, help="Path to scenario TOML config")

    p_sumo = sub.add_parser("export-sumo", help="Export SUMO .nod/.edg/.rou/.add/.sumocfg files")
    p_sumo.add_argument("--config", required=True, help="Path to scenario TOML config")

    args = parser.parse_args()
    if args.command == "run":
        run_pipeline(args.config)
    elif args.command == "export-sumo":
        run_sumo_export(args.config)


if __name__ == "__main__":
    main()
