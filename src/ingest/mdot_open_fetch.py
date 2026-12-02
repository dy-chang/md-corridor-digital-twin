"""Generate the reproducible open Maryland corridor sample dataset and provide MDOT open-data fetch helpers.

The sample dataset models the Baltimore Harbor Corridor (I-95 NB mainline + I-895 Harbor Tunnel
& MD-295 parallel detour corridors) using real Maryland coordinates and MDOT/WZDX schemas.
"""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd


def build_baltimore_sample_dataset(output_dir: Path, seed: int = 42) -> None:
    """Create deterministic open sample CSVs for normal-day calibration and incident-day validation."""
    output_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)

    # 1. Corridor links (Real Baltimore I-95 NB / I-895 NB / MD-295 NB coordinates)
    links = pd.DataFrame(
        [
            # Mainline I-95 NB (4 segments, ~6.4 miles total)
            {
                "link_id": "I95_NB_01",
                "corridor": "mainline_i95_nb",
                "corridor_role": "mainline",
                "road_name": "I-95",
                "sequence": 1,
                "length_miles": 1.6,
                "lanes": 4,
                "free_flow_mph": 60.0,
                "capacity_vph": 7600.0,
                "start_lat": 39.2575,
                "start_lon": -76.6480,
                "end_lat": 39.2688,
                "end_lon": -76.6312,
                "bearing_deg": 48.0,
            },
            {
                "link_id": "I95_NB_02",
                "corridor": "mainline_i95_nb",
                "corridor_role": "mainline",
                "road_name": "I-95",
                "sequence": 2,
                "length_miles": 1.5,
                "lanes": 4,
                "free_flow_mph": 58.0,
                "capacity_vph": 7400.0,
                "start_lat": 39.2688,
                "start_lon": -76.6312,
                "end_lat": 39.2695,
                "end_lon": -76.6050,
                "bearing_deg": 88.0,
            },
            {
                "link_id": "I95_NB_03",
                "corridor": "mainline_i95_nb",
                "corridor_role": "mainline",
                "road_name": "I-95",
                "sequence": 3,
                "length_miles": 1.7,
                "lanes": 4,
                "free_flow_mph": 55.0,
                "capacity_vph": 7200.0,
                "start_lat": 39.2695,
                "start_lon": -76.6050,
                "end_lat": 39.2650,
                "end_lon": -76.5750,
                "bearing_deg": 100.0,
            },
            {
                "link_id": "I95_NB_04",
                "corridor": "mainline_i95_nb",
                "corridor_role": "mainline",
                "road_name": "I-95",
                "sequence": 4,
                "length_miles": 1.6,
                "lanes": 4,
                "free_flow_mph": 60.0,
                "capacity_vph": 7600.0,
                "start_lat": 39.2650,
                "start_lon": -76.5750,
                "end_lat": 39.2825,
                "end_lon": -76.5565,
                "bearing_deg": 39.0,
            },
            # Detour 1: I-895 NB Harbor Tunnel Thruway (3 segments, ~6.1 miles total)
            {
                "link_id": "I895_NB_01",
                "corridor": "detour_i895_nb",
                "corridor_role": "detour",
                "road_name": "I-895",
                "sequence": 1,
                "length_miles": 2.1,
                "lanes": 2,
                "free_flow_mph": 55.0,
                "capacity_vph": 3600.0,
                "start_lat": 39.2360,
                "start_lon": -76.6250,
                "end_lat": 39.2470,
                "end_lon": -76.5920,
                "bearing_deg": 67.0,
            },
            {
                "link_id": "I895_NB_02",
                "corridor": "detour_i895_nb",
                "corridor_role": "detour",
                "road_name": "I-895",
                "sequence": 2,
                "length_miles": 2.0,
                "lanes": 2,
                "free_flow_mph": 50.0,
                "capacity_vph": 3400.0,
                "start_lat": 39.2470,
                "start_lon": -76.5920,
                "end_lat": 39.2675,
                "end_lon": -76.5665,
                "bearing_deg": 44.0,
            },
            {
                "link_id": "I895_NB_03",
                "corridor": "detour_i895_nb",
                "corridor_role": "detour",
                "road_name": "I-895",
                "sequence": 3,
                "length_miles": 2.0,
                "lanes": 2,
                "free_flow_mph": 55.0,
                "capacity_vph": 3600.0,
                "start_lat": 39.2675,
                "start_lon": -76.5665,
                "end_lat": 39.2880,
                "end_lon": -76.5440,
                "bearing_deg": 40.0,
            },
            # Detour 2: MD-295 NB / Russell St parallel urban detour (2 segments, ~4.6 miles)
            {
                "link_id": "MD295_NB_01",
                "corridor": "detour_md295_nb",
                "corridor_role": "detour",
                "road_name": "MD-295",
                "sequence": 1,
                "length_miles": 2.4,
                "lanes": 2,
                "free_flow_mph": 45.0,
                "capacity_vph": 2600.0,
                "start_lat": 39.2440,
                "start_lon": -76.6455,
                "end_lat": 39.2720,
                "end_lon": -76.6310,
                "bearing_deg": 22.0,
            },
            {
                "link_id": "MD295_NB_02",
                "corridor": "detour_md295_nb",
                "corridor_role": "detour",
                "road_name": "MD-295",
                "sequence": 2,
                "length_miles": 2.2,
                "lanes": 2,
                "free_flow_mph": 40.0,
                "capacity_vph": 2400.0,
                "start_lat": 39.2720,
                "start_lon": -76.6310,
                "end_lat": 39.2910,
                "end_lon": -76.6180,
                "bearing_deg": 28.0,
            },
        ]
    )
    links.to_csv(output_dir / "corridor_links.csv", index=False)

    # 2. Sensor locations (midpoints of links + realistic GPS offset + 1 out-of-corridor QA test sensor)
    sensor_rows = []
    for _, row in links.iterrows():
        mid_lat = 0.5 * (row["start_lat"] + row["end_lat"]) + rng.normal(0.0, 0.00035)
        mid_lon = 0.5 * (row["start_lon"] + row["end_lon"]) + rng.normal(0.0, 0.00035)
        sensor_rows.append(
            {
                "sensor_id": f"MD_{row['link_id']}",
                "road_name": row["road_name"],
                "direction": "NB",
                "lat": round(float(mid_lat), 6),
                "lon": round(float(mid_lon), 6),
                "bearing_deg": round(float(row["bearing_deg"] + rng.normal(0.0, 4.0)) % 360.0, 1),
                "sensor_type": "mdot_detector_tmc",
            }
        )
    # Add an opposite-direction sensor to verify bearing QA rejection
    sensor_rows.append(
        {
            "sensor_id": "MD_I95_SB_WRONGDIR",
            "road_name": "I-95",
            "direction": "SB",
            "lat": 39.2692,
            "lon": -76.6180,
            "bearing_deg": 268.0,
            "sensor_type": "mdot_detector_tmc",
        }
    )
    sensors = pd.DataFrame(sensor_rows)
    sensors.to_csv(output_dir / "sensor_locations.csv", index=False)

    # 3. Incidents file (WZDX / MDOT CHART schema)
    incidents = pd.DataFrame(
        [
            {
                "incident_id": "CHART-20240515-0142",
                "date": "2024-05-15",
                "link_id": "I95_NB_03",
                "start_time": "2024-05-15 15:00:00",
                "end_time": "2024-05-15 17:15:00",
                "lanes_closed": 2,
                "severity": "major",
                "description": "Two right lanes blocked on I-95 NB approaching Fort McHenry Tunnel due to multi-vehicle crash",
            }
        ]
    )
    incidents.to_csv(output_dir / "incidents.csv", index=False)

    # 4. Generate 15-minute observations for Normal Day (2024-05-08) & Incident Day (2024-05-15)
    def generate_day(date_str: str, with_incident: bool) -> pd.DataFrame:
        timestamps = pd.date_range(f"{date_str} 00:00:00", periods=96, freq="15min")
        rows = []
        # Track residual queue on I95_NB_03 and spillover to I95_NB_02
        queue_main = 0.0
        queue_i895 = 0.0

        for step, ts in enumerate(timestamps):
            hour = ts.hour + ts.minute / 60.0
            # Realistic weekday bimodal demand factor
            am_peak = 0.56 * np.exp(-0.5 * ((hour - 8.0) / 1.15) ** 2)
            pm_peak = 0.64 * np.exp(-0.5 * ((hour - 16.75) / 1.45) ** 2)
            midday = 0.34 * np.exp(-0.5 * ((hour - 12.5) / 2.6) ** 2)
            base_factor = 0.14 + am_peak + pm_peak + midday

            incident_active = with_incident and (15.0 <= hour < 17.25)
            post_incident_recovery = with_incident and (17.25 <= hour < 18.75)

            # Calculate corridor-level diversion during incident + recovery
            diversion_frac = 0.0
            if incident_active:
                # Ramp up diversion over 30 mins as drivers receive alerts/Waze reroutes
                elapsed = hour - 15.0
                diversion_frac = min(0.24, 0.08 + 0.16 * (elapsed / 0.75))
            elif post_incident_recovery:
                rem = max(0.0, 1.0 - (hour - 17.25) / 1.25)
                diversion_frac = 0.18 * rem

            for _, link in links.iterrows():
                lid = link["link_id"]
                cap = float(link["capacity_vph"])
                ffs = float(link["free_flow_mph"])
                length = float(link["length_miles"])

                # Base demand relative to capacity
                if link["corridor"] == "mainline_i95_nb":
                    demand_ratio = base_factor * 0.96
                elif link["corridor"] == "detour_i895_nb":
                    demand_ratio = base_factor * 0.86
                else:
                    demand_ratio = base_factor * 0.80

                vol = cap * demand_ratio * (1.0 + rng.normal(0.0, 0.025))
                eff_cap = cap

                if with_incident:
                    if lid == "I95_NB_03":
                        if incident_active:
                            eff_cap = cap * 0.48
                        vol = vol * (1.0 - diversion_frac)
                        # Queue dynamics
                        excess = max(0.0, vol - eff_cap) * 0.25
                        discharge = max(0.0, eff_cap - vol) * 0.25
                        queue_main = max(0.0, queue_main + excess - discharge)
                    elif lid == "I95_NB_02":
                        vol = vol * (1.0 - diversion_frac * 0.65)
                        # Spillback from I95_NB_03 reduces effective capacity
                        if queue_main > 180.0:
                            eff_cap = cap * max(0.58, 1.0 - queue_main / 2800.0)
                    elif lid == "I95_NB_04":
                        vol = vol * (1.0 - diversion_frac)
                    elif link["corridor"] == "detour_i895_nb":
                        # 65% of diverted I-95 traffic shifts to I-895 Harbor Tunnel
                        diverted_vph = 7200.0 * base_factor * 0.96 * diversion_frac * 0.62
                        vol = vol + diverted_vph
                        if lid == "I895_NB_02":
                            excess_d = max(0.0, vol - eff_cap) * 0.25
                            disch_d = max(0.0, eff_cap - vol) * 0.25
                            queue_i895 = max(0.0, queue_i895 + excess_d - disch_d)
                    elif link["corridor"] == "detour_md295_nb":
                        diverted_vph = 7200.0 * base_factor * 0.96 * diversion_frac * 0.28
                        vol = vol + diverted_vph

                vc = vol / max(eff_cap, 1.0)
                extra_queue_delay = 0.0
                if lid == "I95_NB_03":
                    extra_queue_delay = (queue_main / 550.0) * 1.4
                elif lid == "I95_NB_02":
                    extra_queue_delay = (queue_main / 850.0) * 0.8
                elif lid == "I895_NB_02":
                    extra_queue_delay = (queue_i895 / 420.0) * 1.1

                # BPR travel time + queue delay + observation noise
                ff_tt_min = (length / ffs) * 60.0
                tt_min = ff_tt_min * (1.0 + 0.22 * (vc**4.0)) + extra_queue_delay
                tt_min = max(ff_tt_min * 0.95, tt_min * (1.0 + rng.normal(0.0, 0.02)))
                speed_mph = float(np.clip((length / (tt_min / 60.0)), 6.0, ffs * 1.05))

                # Inject ~1% realistic missing readings to exercise QA pipeline
                if rng.random() < 0.01:
                    speed_val = np.nan
                    tt_val = np.nan
                else:
                    speed_val = round(speed_mph, 2)
                    tt_val = round(tt_min, 3)

                rows.append(
                    {
                        "sensor_id": f"MD_{lid}",
                        "timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
                        "speed_mph": speed_val,
                        "volume_vph": round(max(50.0, float(vol)), 1),
                        "travel_time_min": tt_val,
                    }
                )
        return pd.DataFrame(rows)

    normal_df = generate_day("2024-05-08", with_incident=False)
    incident_df = generate_day("2024-05-15", with_incident=True)

    normal_df.to_csv(output_dir / "normal_day_15min.csv", index=False)
    incident_df.to_csv(output_dir / "incident_day_15min.csv", index=False)


if __name__ == "__main__":
    sample_dir = Path(__file__).resolve().parents[2] / "data" / "sample"
    build_baltimore_sample_dataset(sample_dir)
    print(f"Generated open Maryland corridor sample dataset in {sample_dir}")
