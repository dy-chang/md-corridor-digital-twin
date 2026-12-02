from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd


DIRECTION_TO_BEARING = {
    "N": 0.0,
    "NB": 0.0,
    "NORTH": 0.0,
    "NORTHBOUND": 0.0,
    "NE": 45.0,
    "E": 90.0,
    "EB": 90.0,
    "EAST": 90.0,
    "EASTBOUND": 90.0,
    "SE": 135.0,
    "S": 180.0,
    "SB": 180.0,
    "SOUTH": 180.0,
    "SOUTHBOUND": 180.0,
    "SW": 225.0,
    "W": 270.0,
    "WB": 270.0,
    "WEST": 270.0,
    "WESTBOUND": 270.0,
    "NW": 315.0,
}


def _find_col(df: pd.DataFrame, candidates: list[str], required: bool = True) -> str | None:
    lower_map = {c.lower().strip(): c for c in df.columns}
    for cand in candidates:
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    if required:
        raise ValueError(
            f"Missing required column. Expected one of {candidates}, got {list(df.columns)}"
        )
    return None


def normalize_inrix_sensors(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize RITIS/INRIX TMC_Identification or Detector metadata CSV to unified sensor schema."""
    id_col = _find_col(df, ["sensor_id", "tmc", "tmc_code", "detector_id", "station_id"])
    road_col = _find_col(df, ["road", "road_name", "route", "corridor"], required=False)
    dir_col = _find_col(df, ["direction", "dir", "bound"], required=False)
    lat_col = _find_col(df, ["latitude", "lat", "start_latitude"])
    lon_col = _find_col(df, ["longitude", "lon", "lng", "start_longitude"])
    bearing_col = _find_col(df, ["bearing_deg", "bearing", "heading"], required=False)
    miles_col = _find_col(df, ["miles", "length_miles"], required=False)

    out = pd.DataFrame()
    out["sensor_id"] = df[id_col].astype(str).str.strip()
    out["road_name"] = df[road_col].astype(str).str.strip() if road_col else "UNKNOWN"
    out["direction"] = df[dir_col].astype(str).str.strip().str.upper() if dir_col else "NB"
    out["lat"] = pd.to_numeric(df[lat_col], errors="coerce")
    out["lon"] = pd.to_numeric(df[lon_col], errors="coerce")

    if bearing_col:
        out["bearing_deg"] = pd.to_numeric(df[bearing_col], errors="coerce")
    else:
        out["bearing_deg"] = out["direction"].map(DIRECTION_TO_BEARING).fillna(30.0)

    out["segment_miles"] = (
        pd.to_numeric(df[miles_col], errors="coerce").fillna(1.0) if miles_col else 1.0
    )
    out["sensor_type"] = "inrix_tmc"
    return out.dropna(subset=["lat", "lon"]).reset_index(drop=True)


def normalize_inrix_readings(
    df: pd.DataFrame,
    interval_minutes: int = 15,
    min_confidence_score: float = 0.0,
) -> pd.DataFrame:
    """Normalize RITIS/INRIX 5-min or 15-min probe/detector readings to unified 15-min schema."""
    id_col = _find_col(df, ["sensor_id", "tmc_code", "tmc", "detector_id"])
    ts_col = _find_col(df, ["timestamp", "measurement_tstamp", "tstamp", "datetime"])
    speed_col = _find_col(df, ["speed_mph", "speed", "average_speed"])
    tt_min_col = _find_col(df, ["travel_time_min", "travel_time_minutes"], required=False)
    tt_sec_col = _find_col(df, ["travel_time_seconds", "travel_time_sec"], required=False)
    vol_col = _find_col(df, ["volume_vph", "volume", "flow_vph"], required=False)
    conf_col = _find_col(df, ["confidence_score", "cvalue"], required=False)

    work = df.copy()
    if conf_col and min_confidence_score > 0:
        work = work[pd.to_numeric(work[conf_col], errors="coerce").fillna(0) >= min_confidence_score]

    out = pd.DataFrame()
    out["sensor_id"] = work[id_col].astype(str).str.strip()
    out["timestamp"] = pd.to_datetime(work[ts_col], errors="coerce")
    out["speed_mph"] = pd.to_numeric(work[speed_col], errors="coerce")

    if tt_min_col:
        out["travel_time_min"] = pd.to_numeric(work[tt_min_col], errors="coerce")
    elif tt_sec_col:
        out["travel_time_min"] = pd.to_numeric(work[tt_sec_col], errors="coerce") / 60.0
    else:
        out["travel_time_min"] = np.nan

    if vol_col:
        out["volume_vph"] = pd.to_numeric(work[vol_col], errors="coerce")
    else:
        out["volume_vph"] = np.nan

    out = out.dropna(subset=["timestamp"]).copy()
    # Resample to uniform 15-minute bins
    out["timestamp"] = out["timestamp"].dt.floor(f"{interval_minutes}min")
    agg = (
        out.groupby(["sensor_id", "timestamp"], as_index=False)
        .agg(
            speed_mph=("speed_mph", "mean"),
            volume_vph=("volume_vph", "mean"),
            travel_time_min=("travel_time_min", "mean"),
        )
        .sort_values(["sensor_id", "timestamp"])
        .reset_index(drop=True)
    )
    return agg


def load_inrix_dataset(
    sensors_path: Path,
    observations_path: Path,
    historical_profile_path: Path,
    incidents_path: Path,
    interval_minutes: int = 15,
    min_confidence_score: float = 0.0,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load local licensed INRIX/RITIS CSV exports without requiring proprietary files in Git."""
    for req_path in [sensors_path, observations_path]:
        if not Path(req_path).exists():
            raise FileNotFoundError(
                f"Local INRIX file not found: {req_path}. "
                "Place your licensed CSV exports in data/local/inrix/ (gitignored) "
                "or run with configs/incident_closure.toml for the open sample dataset."
            )

    sensors = normalize_inrix_sensors(pd.read_csv(sensors_path))
    observations = normalize_inrix_readings(
        pd.read_csv(observations_path),
        interval_minutes=interval_minutes,
        min_confidence_score=min_confidence_score,
    )

    if Path(historical_profile_path).exists():
        historical = normalize_inrix_readings(
            pd.read_csv(historical_profile_path),
            interval_minutes=interval_minutes,
            min_confidence_score=min_confidence_score,
        )
    else:
        historical = observations.copy()

    if Path(incidents_path).exists():
        incidents = pd.read_csv(incidents_path)
    else:
        incidents = pd.DataFrame(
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

    return sensors, observations, historical, incidents
