import pandas as pd
from src.matching.spatial_matcher import match_sensors_to_links


def test_spatial_matcher_rejects_opposite_direction():
    links = pd.DataFrame(
        [
            {
                "link_id": "I95_NB_01",
                "corridor": "mainline_i95_nb",
                "corridor_role": "mainline",
                "road_name": "I-95",
                "start_lat": 39.2600,
                "start_lon": -76.6400,
                "end_lat": 39.2700,
                "end_lon": -76.6300,
                "bearing_deg": 45.0,
            }
        ]
    )
    sensors = pd.DataFrame(
        [
            {
                "sensor_id": "S_GOOD",
                "road_name": "I-95",
                "lat": 39.2651,
                "lon": -76.6350,
                "bearing_deg": 48.0,
            },
            {
                "sensor_id": "S_OPPOSITE",
                "road_name": "I-95",
                "lat": 39.2651,
                "lon": -76.6350,
                "bearing_deg": 225.0,
            },
        ]
    )
    res = match_sensors_to_links(sensors, links, max_distance_meters=250.0, max_bearing_diff_deg=35.0)
    assert len(res.matched_sensors) == 1
    assert res.matched_sensors.iloc[0]["sensor_id"] == "S_GOOD"
    assert len(res.unmatched_sensors) == 1
    assert res.unmatched_sensors.iloc[0]["rejection_reason"] == "bearing_mismatch"
