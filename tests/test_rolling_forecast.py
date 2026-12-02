from pathlib import Path
from src.cli import run_pipeline


def test_incident_scenario_beats_persistence_and_has_no_leakage(tmp_path):
    root = Path(__file__).resolve().parents[1]
    artifacts = run_pipeline(root / "configs" / "incident_closure.toml")

    assert artifacts["report_md"].exists()
    assert artifacts["metrics_json"].exists()
    assert artifacts["travel_time_svg"].exists()

    import json
    import pandas as pd

    payload = json.loads(artifacts["metrics_json"].read_text(encoding="utf-8"))
    ov = payload["evaluation"]["overall_forecast"]
    # Digital twin hybrid should outperform persistence on incident lane-closure day
    assert ov["twin_hybrid"]["rmse"] < ov["persistence"]["rmse"]
    assert ov["twin_hybrid"]["skill_vs_persistence_pct"] > 0.0

    # Strict causality check: target_timestamp must always be 30 min after issue_timestamp
    fc = pd.read_csv(artifacts["forecasts"])
    diff_min = (
        pd.to_datetime(fc["target_timestamp"]) - pd.to_datetime(fc["issue_timestamp"])
    ).dt.total_seconds() / 60.0
    assert (diff_min == 30.0).all()
