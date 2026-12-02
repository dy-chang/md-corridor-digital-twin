from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import tomllib


@dataclass(frozen=True)
class ScenarioConfig:
    name: str
    description: str
    date: str
    interval_minutes: int
    forecast_horizon_minutes: int
    corridor_name: str


@dataclass(frozen=True)
class DataConfig:
    source: str
    links_path: Path
    sensors_path: Path
    observations_path: Path
    historical_profile_path: Path
    incidents_path: Path
    min_confidence_score: float = 0.0
    baseline_dates: tuple[str, ...] = ()
    zone_ids: tuple[int, ...] = ()


@dataclass(frozen=True)
class MatchingConfig:
    max_distance_meters: float
    max_bearing_diff_deg: float


@dataclass(frozen=True)
class SimulationConfig:
    engine: str
    bpr_alpha: float
    bpr_beta: float
    detour_logit_theta: float
    queue_spillover_weight: float
    congestion_speed_ratio_threshold: float


@dataclass(frozen=True)
class PipelineConfig:
    scenario: ScenarioConfig
    data: DataConfig
    matching: MatchingConfig
    simulation: SimulationConfig
    output_dir: Path
    root_dir: Path


def load_config(config_path: str | Path) -> PipelineConfig:
    path = Path(config_path).resolve()
    root_dir = path.parent.parent if path.parent.name == "configs" else Path.cwd()
    with path.open("rb") as f:
        raw = tomllib.load(f)

    def resolve_rel(rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else (root_dir / p)

    sc = raw["scenario"]
    dt = raw["data"]
    mt = raw["matching"]
    sm = raw["simulation"]
    out = raw["output"]

    return PipelineConfig(
        scenario=ScenarioConfig(
            name=sc["name"],
            description=sc["description"],
            date=sc["date"],
            interval_minutes=int(sc.get("interval_minutes", 15)),
            forecast_horizon_minutes=int(sc.get("forecast_horizon_minutes", 30)),
            corridor_name=sc.get("corridor_name", "Corridor"),
        ),
        data=DataConfig(
            source=dt.get("source", "open_sample"),
            links_path=resolve_rel(dt["links_path"]),
            sensors_path=resolve_rel(dt["sensors_path"]),
            observations_path=resolve_rel(dt["observations_path"]),
            historical_profile_path=resolve_rel(dt["historical_profile_path"]),
            incidents_path=resolve_rel(dt["incidents_path"]),
            min_confidence_score=float(dt.get("min_confidence_score", 0.0)),
            baseline_dates=tuple(str(d) for d in dt.get("baseline_dates", [])),
            zone_ids=tuple(int(z) for z in dt.get("zone_ids", [])),
        ),
        matching=MatchingConfig(
            max_distance_meters=float(mt.get("max_distance_meters", 250.0)),
            max_bearing_diff_deg=float(mt.get("max_bearing_diff_deg", 35.0)),
        ),
        simulation=SimulationConfig(
            engine=sm.get("engine", "meso_twin"),
            bpr_alpha=float(sm.get("bpr_alpha", 0.22)),
            bpr_beta=float(sm.get("bpr_beta", 4.0)),
            detour_logit_theta=float(sm.get("detour_logit_theta", 0.28)),
            queue_spillover_weight=float(sm.get("queue_spillover_weight", 0.35)),
            congestion_speed_ratio_threshold=float(
                sm.get("congestion_speed_ratio_threshold", 0.70)
            ),
        ),
        output_dir=resolve_rel(out["dir"]),
        root_dir=root_dir,
    )
