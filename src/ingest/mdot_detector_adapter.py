"""Adapter for real Maryland DOT CHART / RITIS Lane_Readings CSVs, Inventory.csv, and MDOT_CHART incident logs.

Raw detector and incident CSVs stay strictly inside gitignored `data/local/`.
This module aggregates 5-minute lane-level readings into 15-minute station-level
observations (volume in veh/hr, volume-weighted speed in mph) for the digital twin pipeline.
"""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd


def load_mdot_inventory(inventory_path: Path, zone_ids: list[int] | None = None) -> pd.DataFrame:
    """Load RITIS/MDOT Detector Inventory.csv and normalize to unified sensor schema."""
    inv = pd.read_csv(inventory_path)
    if zone_ids:
        inv = inv[inv["zone_id"].isin(zone_ids)].copy()

    out = pd.DataFrame()
    out["sensor_id"] = inv["zone_id"].astype(str)
    out["road_name"] = inv["road"].astype(str).str.strip()
    out["direction"] = inv["direction"].astype(str).str.strip()
    out["location_description"] = inv["location_description"].astype(str).str.strip()
    out["lat"] = pd.to_numeric(inv["latitude"], errors="coerce")
    out["lon"] = pd.to_numeric(inv["longitude"], errors="coerce")
    out["bearing_deg"] = pd.to_numeric(inv["bearing"], errors="coerce").fillna(0.0)
    out["sensor_type"] = "mdot_chart_detector"
    return out.dropna(subset=["lat", "lon"]).reset_index(drop=True)


def aggregate_lane_readings_dir(
    readings_dir: Path,
    target_dates: list[str] | None = None,
    zone_group_map: dict[str, str] | None = None,
    interval_minutes: int = 15,
) -> pd.DataFrame:
    """Read Lane_Readings_*.csv files in `readings_dir` and aggregate to 15-min station readings.

    Parameters
    ----------
    readings_dir:
        Directory containing `Lane_Readings_<zone>-<lane>-<id>.csv` files.
    target_dates:
        Optional list of YYYY-MM-DD dates to filter for fast processing.
    zone_group_map:
        Optional mapping merging co-located zone_ids (e.g., `{'103007': '103006'}`) into one station.
    interval_minutes:
        Target aggregation bin width (default 15 minutes).
    """
    csv_files = sorted(readings_dir.glob("Lane_Readings_*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No Lane_Readings_*.csv files found in {readings_dir}")

    date_set = set(target_dates) if target_dates else None
    frames = []
    for fpath in csv_files:
        df = pd.read_csv(
            fpath,
            usecols=["zone_id", "lane_number", "measurement_start", "speed", "volume", "quality"],
        )
        # Fast string date filter before datetime parsing
        if date_set is not None:
            df = df[df["measurement_start"].astype(str).str.slice(0, 10).isin(date_set)].copy()
        if df.empty:
            continue
        frames.append(df)

    if not frames:
        return pd.DataFrame(columns=["sensor_id", "timestamp", "speed_mph", "volume_vph"])

    all_df = pd.concat(frames, ignore_index=True)
    # Strip timezone offset to keep local Maryland wall-clock timestamps consistent
    ts_local = all_df["measurement_start"].astype(str).str.slice(0, 19)
    all_df["ts"] = pd.to_datetime(ts_local, errors="coerce")
    all_df = all_df.dropna(subset=["ts"]).copy()

    all_df["sensor_id"] = all_df["zone_id"].astype(str)
    if zone_group_map:
        all_df["sensor_id"] = all_df["sensor_id"].replace(zone_group_map)

    all_df["speed"] = pd.to_numeric(all_df["speed"], errors="coerce")
    all_df["volume"] = pd.to_numeric(all_df["volume"], errors="coerce").fillna(0.0)
    all_df["bin_5m"] = all_df["ts"].dt.floor("5min")
    all_df["bin_15m"] = all_df["ts"].dt.floor(f"{interval_minutes}min")

    # Step 1: Across lanes within each 5-min bin, sum volume and compute volume-weighted speed
    all_df["speed_x_vol"] = all_df["speed"].fillna(0.0) * np.where(all_df["speed"].notna(), all_df["volume"], 0.0)
    all_df["valid_vol_for_speed"] = np.where(all_df["speed"].notna(), all_df["volume"], 0.0)

    per_5m = (
        all_df.groupby(["sensor_id", "bin_15m", "bin_5m"], as_index=False)
        .agg(
            vol_5m=("volume", "sum"),
            speed_x_vol=("speed_x_vol", "sum"),
            valid_vol=("valid_vol_for_speed", "sum"),
            simple_speed=("speed", "mean"),
        )
    )
    per_5m["speed_5m"] = np.where(
        per_5m["valid_vol"] > 0,
        per_5m["speed_x_vol"] / per_5m["valid_vol"],
        per_5m["simple_speed"],
    )

    # Step 2: Aggregate 5-min bins to 15-min intervals (mean 5-min volume * 12 = vph)
    per_15m = (
        per_5m.groupby(["sensor_id", "bin_15m"], as_index=False)
        .agg(
            speed_mph=("speed_5m", "mean"),
            mean_vol_5m=("vol_5m", "mean"),
        )
        .rename(columns={"bin_15m": "timestamp"})
    )
    per_15m["volume_vph"] = (per_15m["mean_vol_5m"] * 12.0).round(1)
    per_15m["speed_mph"] = per_15m["speed_mph"].round(2)

    return (
        per_15m[["sensor_id", "timestamp", "speed_mph", "volume_vph"]]
        .sort_values(["sensor_id", "timestamp"])
        .reset_index(drop=True)
    )


def parse_mdot_chart_incidents(
    chart_csv_path: Path,
    target_date: str,
    road_filter: str = "I-695",
    location_keyword_to_link: dict[str, str] | None = None,
) -> pd.DataFrame:
    """Parse MDOT_CHART_YYYY.csv into standardized incident rows for a target date."""
    ch = pd.read_csv(chart_csv_path)
    ch["lanes_closed"] = pd.to_numeric(ch["Max Lanes Closed"], errors="coerce").fillna(0)
    ch["start_time"] = pd.to_datetime(
        ch["Start time"].astype(str).str.replace(r"\s-[0-9]{2}:[0-9]{2}$", "", regex=True),
        format="mixed",
        errors="coerce",
    )
    ch["end_time"] = pd.to_datetime(
        ch["Closed time"].astype(str).str.replace(r"\s-[0-9]{2}:[0-9]{2}$", "", regex=True),
        format="mixed",
        errors="coerce",
    )

    mask = (
        (ch["start_time"].dt.strftime("%Y-%m-%d") == target_date)
        & ch["Location"].astype(str).str.contains(road_filter, case=False, na=False)
        & (ch["lanes_closed"] >= 1)
    )
    sub = ch[mask].copy()
    if sub.empty:
        return pd.DataFrame(
            columns=["incident_id", "date", "link_id", "start_time", "end_time", "lanes_closed", "severity", "description"]
        )

    rows = []
    for idx, r in sub.iterrows():
        loc = str(r["Location"])
        matched_link = None
        if location_keyword_to_link:
            for kw, lid in location_keyword_to_link.items():
                if kw.upper() in loc.upper():
                    matched_link = lid
                    break
        if matched_link is None:
            continue
        rows.append(
            {
                "incident_id": f"CHART-{target_date.replace('-', '')}-{idx}",
                "date": target_date,
                "link_id": matched_link,
                "start_time": r["start_time"],
                "end_time": r["end_time"],
                "lanes_closed": int(min(r["lanes_closed"], 3)),
                "severity": "major" if r["lanes_closed"] >= 2 else "minor",
                "description": f"{r['Standardized Type']}: {loc}",
            }
        )
    return pd.DataFrame(rows)
