from pathlib import Path
from src.cli import run_pipeline, run_sumo_export


def test_normal_day_and_sumo_export():
    root = Path(__file__).resolve().parents[1]
    normal_artifacts = run_pipeline(root / "configs" / "normal_day.toml")
    assert normal_artifacts["report_md"].exists()

    sumo_dir = run_sumo_export(root / "configs" / "incident_closure.toml")
    assert (sumo_dir / "corridor.nod.xml").exists()
    assert (sumo_dir / "corridor.edg.xml").exists()
    assert (sumo_dir / "demand_15min.rou.xml").exists()
    assert (sumo_dir / "closures.add.xml").exists()
    assert (sumo_dir / "scenario.sumocfg").exists()
