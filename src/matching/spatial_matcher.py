from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import math
import pandas as pd


EARTH_RADIUS_M = 6_371_000.0


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(max(1e-12, 1.0 - a)))


def point_to_segment_distance_meters(
    lat: float,
    lon: float,
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """Approximate planar projection distance in meters from point to segment."""
    mean_lat = math.radians((lat1 + lat2) * 0.5)
    m_per_deg_lat = 111_132.0
    m_per_deg_lon = 111_320.0 * math.cos(mean_lat)

    px, py = (lon - lon1) * m_per_deg_lon, (lat - lat1) * m_per_deg_lat
    dx, dy = (lon2 - lon1) * m_per_deg_lon, (lat2 - lat1) * m_per_deg_lat
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq <= 1e-9:
        return haversine_meters(lat, lon, lat1, lon1)

    t = max(0.0, min(1.0, (px * dx + py * dy) / seg_len_sq))
    proj_x = t * dx
    proj_y = t * dy
    return math.hypot(px - proj_x, py - proj_y)


def angular_diff_deg(a: float, b: float) -> float:
    diff = abs((a - b) % 360.0)
    return min(diff, 360.0 - diff)


@dataclass
class MatchingResult:
    matched_sensors: pd.DataFrame
    unmatched_sensors: pd.DataFrame
    qa_summary: dict[str, Any]


def match_sensors_to_links(
    sensors: pd.DataFrame,
    links: pd.DataFrame,
    max_distance_meters: float = 250.0,
    max_bearing_diff_deg: float = 35.0,
) -> MatchingResult:
    """Match point sensors/TMCs to directed corridor links using distance, heading, and road name."""
    matched_rows = []
    unmatched_rows = []

    for _, sensor in sensors.iterrows():
        s_lat = float(sensor["lat"])
        s_lon = float(sensor["lon"])
        s_bearing = float(sensor["bearing_deg"])
        s_road = str(sensor.get("road_name", "")).upper().strip()

        best_candidate = None
        best_score = float("inf")
        best_reason = "no_link_within_distance"

        for _, link in links.iterrows():
            dist_m = point_to_segment_distance_meters(
                s_lat,
                s_lon,
                float(link["start_lat"]),
                float(link["start_lon"]),
                float(link["end_lat"]),
                float(link["end_lon"]),
            )
            bearing_diff = angular_diff_deg(s_bearing, float(link["bearing_deg"]))
            road_match = s_road == str(link["road_name"]).upper().strip()

            if dist_m > max_distance_meters:
                continue
            if bearing_diff > max_bearing_diff_deg:
                best_reason = "bearing_mismatch"
                continue

            # Weighted matching cost (lower is better); prefer exact road-name match
            road_penalty = 0.0 if road_match else 75.0
            score = dist_m + 2.0 * bearing_diff + road_penalty
            if score < best_score:
                best_score = score
                best_candidate = {
                    "sensor_id": sensor["sensor_id"],
                    "link_id": link["link_id"],
                    "corridor": link["corridor"],
                    "corridor_role": link["corridor_role"],
                    "sensor_road": s_road,
                    "link_road": link["road_name"],
                    "road_name_match": road_match,
                    "snap_distance_m": round(dist_m, 2),
                    "bearing_diff_deg": round(bearing_diff, 2),
                    "match_score": round(score, 2),
                }

        if best_candidate is not None:
            matched_rows.append(best_candidate)
        else:
            unmatched_rows.append(
                {
                    "sensor_id": sensor["sensor_id"],
                    "road_name": s_road,
                    "lat": s_lat,
                    "lon": s_lon,
                    "bearing_deg": s_bearing,
                    "rejection_reason": best_reason,
                }
            )

    matched_df = pd.DataFrame(matched_rows)
    unmatched_df = pd.DataFrame(unmatched_rows)

    qa_summary = {
        "total_sensors": int(len(sensors)),
        "matched_sensors": int(len(matched_df)),
        "unmatched_sensors": int(len(unmatched_df)),
        "match_rate_pct": round(100.0 * len(matched_df) / max(len(sensors), 1), 2),
        "links_covered": int(matched_df["link_id"].nunique()) if not matched_df.empty else 0,
        "total_links": int(len(links)),
        "mean_snap_distance_m": (
            round(float(matched_df["snap_distance_m"].mean()), 2)
            if not matched_df.empty
            else 0.0
        ),
        "max_snap_distance_m": (
            round(float(matched_df["snap_distance_m"].max()), 2)
            if not matched_df.empty
            else 0.0
        ),
        "mean_bearing_diff_deg": (
            round(float(matched_df["bearing_diff_deg"].mean()), 2)
            if not matched_df.empty
            else 0.0
        ),
    }

    return MatchingResult(
        matched_sensors=matched_df,
        unmatched_sensors=unmatched_df,
        qa_summary=qa_summary,
    )
