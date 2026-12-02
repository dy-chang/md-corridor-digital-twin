from pathlib import Path
import pandas as pd
from src.ingest.inrix_adapter import normalize_inrix_readings, normalize_inrix_sensors
from src.ingest.mdot_detector_adapter import (
    aggregate_lane_readings_dir,
    load_mdot_inventory,
    parse_mdot_chart_incidents,
)


def test_inrix_sensor_and_reading_normalization():
    raw_tmc = pd.DataFrame(
        [
            {
                "tmc": "110+04512",
                "road": "I-95",
                "direction": "NORTHBOUND",
                "start_latitude": 39.269,
                "start_longitude": -76.605,
                "miles": 1.4,
            }
        ]
    )
    sensors = normalize_inrix_sensors(raw_tmc)
    assert sensors.iloc[0]["sensor_id"] == "110+04512"
    assert sensors.iloc[0]["bearing_deg"] == 0.0

    raw_readings = pd.DataFrame(
        [
            {
                "tmc_code": "110+04512",
                "measurement_tstamp": "2024-05-15 15:00:00",
                "speed": 42.0,
                "travel_time_seconds": 120.0,
                "confidence_score": 30,
            },
            {
                "tmc_code": "110+04512",
                "measurement_tstamp": "2024-05-15 15:05:00",
                "speed": 38.0,
                "travel_time_seconds": 132.0,
                "confidence_score": 30,
            },
            {
                "tmc_code": "110+04512",
                "measurement_tstamp": "2024-05-15 15:10:00",
                "speed": 10.0,
                "travel_time_seconds": 500.0,
                "confidence_score": 10,  # Filtered out by min_confidence_score=20
            },
        ]
    )
    agg = normalize_inrix_readings(raw_readings, interval_minutes=15, min_confidence_score=20)
    assert len(agg) == 1
    assert abs(agg.iloc[0]["speed_mph"] - 40.0) < 1e-6
    assert abs(agg.iloc[0]["travel_time_min"] - 2.1) < 1e-6


def test_mdot_detector_and_chart_adapter(tmp_path: Path):
    inv_path = tmp_path / "Inventory.csv"
    pd.DataFrame(
        [
            {
                "zone_id": 95020,
                "road": "I-695",
                "direction": "Outer Loop",
                "location_description": "I-695 (O/L) AT CHARLES ST.",
                "latitude": 39.4174,
                "longitude": -76.6297,
                "bearing": 331.0,
            }
        ]
    ).to_csv(inv_path, index=False)
    sensors = load_mdot_inventory(inv_path, zone_ids=[95020])
    assert len(sensors) == 1
    assert sensors.iloc[0]["sensor_id"] == "95020"

    readings_dir = tmp_path / "readings"
    readings_dir.mkdir()
    pd.DataFrame(
        [
            {"zone_id": 95020, "lane_number": 1, "measurement_start": "2024-09-12T11:30:00-04:00", "speed": 20.0, "volume": 100, "quality": 0},
            {"zone_id": 95020, "lane_number": 2, "measurement_start": "2024-09-12T11:30:00-04:00", "speed": 30.0, "volume": 100, "quality": 0},
        ]
    ).to_csv(readings_dir / "Lane_Readings_95020-1-1.csv", index=False)

    agg = aggregate_lane_readings_dir(readings_dir, target_dates=["2024-09-12"])
    assert len(agg) == 1
    assert abs(agg.iloc[0]["speed_mph"] - 25.0) < 1e-6
    assert abs(agg.iloc[0]["volume_vph"] - 2400.0) < 1e-6

    chart_path = tmp_path / "MDOT_CHART_2024.csv"
    pd.DataFrame(
        [
            {
                "Standardized Type": "Injuries Involved",
                "Start time": "9/12/24 11:23 AM -04:00",
                "Closed time": "9/12/24 12:46 PM -04:00",
                "Location": "I-695 OUTER LOOP PRIOR TO EXIT 25 MD 139 CHARLES ST (OL)",
                "Max Lanes Closed": 3,
            }
        ]
    ).to_csv(chart_path, index=False)
    inc = parse_mdot_chart_incidents(
        chart_path,
        target_date="2024-09-12",
        road_filter="I-695",
        location_keyword_to_link={"CHARLES": "I695_OL_02_YORK"},
    )
    assert len(inc) == 1
    assert inc.iloc[0]["link_id"] == "I695_OL_02_YORK"
    assert int(inc.iloc[0]["lanes_closed"]) == 3
