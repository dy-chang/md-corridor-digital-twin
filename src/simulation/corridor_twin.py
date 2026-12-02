from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import SimulationConfig


def _active_closure_fraction(
    incidents: pd.DataFrame,
    link_id: str,
    lanes: int,
    timestamp: pd.Timestamp,
) -> float:
    """Return remaining capacity fraction in [0.15, 1.0] for a link at timestamp."""
    if incidents.empty:
        return 1.0
    hits = incidents[
        (incidents["link_id"] == link_id)
        & (incidents["start_time"] <= timestamp)
        & (incidents["end_time"] > timestamp)
    ]
    if hits.empty:
        return 1.0
    row = hits.sort_values("lanes_closed", ascending=False).iloc[0]
    lanes_closed = float(row["lanes_closed"])
    # For severe multi-lane crashes (>=3 lanes, e.g. MDOT CHART "Max Lanes Closed"),
    # model staged responder reopening over the second half of the incident window.
    if lanes_closed >= 3.0:
        total_sec = max(900.0, (pd.Timestamp(row["end_time"]) - pd.Timestamp(row["start_time"])).total_seconds())
        elapsed_frac = (timestamp - pd.Timestamp(row["start_time"])).total_seconds() / total_sec
        if elapsed_frac > 0.45:
            taper = max(0.30, 1.0 - (elapsed_frac - 0.45) / 0.65)
            lanes_closed = lanes_closed * taper
    # Lane-closure capacity reduction includes rubbernecking/merge friction (HCM-style factor)
    open_ratio = max(0.20, (lanes - lanes_closed) / max(lanes, 1))
    friction = 0.94 if lanes_closed > 0 else 1.0
    return max(0.20, open_ratio * friction)


def run_corridor_twin(
    links: pd.DataFrame,
    baseline_demand: pd.DataFrame,
    incidents: pd.DataFrame,
    sim_cfg: SimulationConfig,
    interval_minutes: int = 15,
) -> pd.DataFrame:
    """Run 15-minute dynamic corridor simulation with lane closures, queue spillback, and logit detour.

    Parameters
    ----------
    links:
        Corridor link attributes (length_miles, lanes, free_flow_mph, capacity_vph, corridor, sequence).
    baseline_demand:
        DataFrame with columns [link_id, timestamp, base_volume_vph] representing normal 15-min demand.
    incidents:
        Incident/lane-closure log for the scenario date.
    sim_cfg:
        Simulation parameters (BPR alpha/beta, logit theta, spillover weight).
    """
    dt_hours = interval_minutes / 60.0
    links_sorted = links.sort_values(["corridor", "sequence"]).reset_index(drop=True)
    link_meta = links_sorted.set_index("link_id").to_dict(orient="index")

    timestamps = sorted(baseline_demand["timestamp"].unique())
    demand_lookup = (
        baseline_demand.set_index(["timestamp", "link_id"])["base_volume_vph"].to_dict()
    )

    # Track per-link standing queue (vehicles) across 15-min intervals
    queues: dict[str, float] = {lid: 0.0 for lid in link_meta}
    prev_mainline_delay_min = 0.0
    prev_diversion_frac = 0.0

    mainline_links = links_sorted[links_sorted["corridor_role"] == "mainline"]["link_id"].tolist()
    detour_corridors = sorted(
        links_sorted[links_sorted["corridor_role"] == "detour"]["corridor"].unique().tolist()
    )

    records = []
    for ts in timestamps:
        ts_pd = pd.Timestamp(ts)

        # Compute dynamic logit diversion share based on previous interval's excess mainline delay
        # Plus immediate alert response when an incident is active on mainline
        any_mainline_incident = any(
            _active_closure_fraction(incidents, lid, int(link_meta[lid]["lanes"]), ts_pd) < 0.99
            for lid in mainline_links
        )
        target_diversion = 0.0
        if any_mainline_incident or prev_mainline_delay_min > 1.2:
            # Smooth logit-style diversion response (capped at 25% of mainline demand)
            logit_term = 1.0 / (1.0 + np.exp(-sim_cfg.detour_logit_theta * (prev_mainline_delay_min - 2.5)))
            alert_boost = 0.07 if any_mainline_incident else 0.0
            target_diversion = min(0.25, 0.24 * logit_term + alert_boost)
        # Gradual driver adaptation (exponential smoothing across 15-min steps)
        diversion_frac = 0.55 * prev_diversion_frac + 0.45 * target_diversion
        prev_diversion_frac = diversion_frac

        # Estimate total diverted mainline volume (veh/hr) from the bottleneck corridor
        mainline_base_vols = [
            float(demand_lookup.get((ts_pd, lid), 1000.0)) for lid in mainline_links
        ]
        ref_mainline_vol = float(np.mean(mainline_base_vols)) if mainline_base_vols else 0.0
        diverted_total_vph = ref_mainline_vol * diversion_frac

        # Split diverted volume across detour corridors proportional to their total capacity
        detour_caps = {}
        for dcor in detour_corridors:
            d_links = links_sorted[links_sorted["corridor"] == dcor]
            detour_caps[dcor] = float(d_links["capacity_vph"].mean())
        total_detour_cap = sum(detour_caps.values()) or 1.0

        # Evaluate links in reverse sequence within each corridor so downstream queues can spill upstream
        step_results: dict[str, dict] = {}
        for corridor, grp in links_sorted.groupby("corridor", sort=False):
            ordered = grp.sort_values("sequence", ascending=False)
            downstream_queue = 0.0

            for _, link in ordered.iterrows():
                lid = str(link["link_id"])
                cap = float(link["capacity_vph"])
                ffs = float(link["free_flow_mph"])
                length = float(link["length_miles"])
                lanes = int(link["lanes"])
                role = str(link["corridor_role"])

                base_vol = float(demand_lookup.get((ts_pd, lid), cap * 0.4))
                if role == "mainline":
                    sim_vol = base_vol * (1.0 - diversion_frac)
                else:
                    share = detour_caps.get(corridor, 0.0) / total_detour_cap
                    sim_vol = base_vol + diverted_total_vph * share * 0.90

                cap_frac = _active_closure_fraction(incidents, lid, lanes, ts_pd)
                eff_cap = cap * cap_frac

                # Apply spillback capacity reduction from immediate downstream queue
                if downstream_queue > 160.0:
                    spill_factor = max(
                        0.55,
                        1.0 - sim_cfg.queue_spillover_weight * (downstream_queue / 1000.0),
                    )
                    eff_cap *= spill_factor

                # Point-queue conservation bounded by physical link jam-density storage (~140 veh/mi/lane)
                arrivals = sim_vol * dt_hours
                max_service = eff_cap * dt_hours
                prev_q = queues[lid]
                max_link_storage = length * lanes * 140.0
                new_q = min(max_link_storage, max(0.0, prev_q + arrivals - max_service))
                avg_q = 0.5 * (prev_q + new_q)
                queues[lid] = new_q

                vc = sim_vol / max(eff_cap, 1.0)
                ff_tt_min = (length / ffs) * 60.0
                # Cap BPR v/c at 1.15 to avoid double-counting oversaturated delay with the point-queue term
                vc_bpr = min(vc, 1.15)
                bpr_tt = ff_tt_min * (1.0 + sim_cfg.bpr_alpha * (vc_bpr**sim_cfg.bpr_beta))
                queue_delay_min = (avg_q / max(eff_cap / 60.0, 1.0)) * 0.14
                sim_tt_min = max(ff_tt_min, bpr_tt + queue_delay_min)
                sim_speed_mph = float(np.clip(length / (sim_tt_min / 60.0), 5.0, ffs))

                step_results[lid] = {
                    "timestamp": ts_pd,
                    "link_id": lid,
                    "corridor": corridor,
                    "corridor_role": role,
                    "sim_volume_vph": round(sim_vol, 1),
                    "effective_capacity_vph": round(eff_cap, 1),
                    "vc_ratio": round(vc, 3),
                    "queue_veh": round(new_q, 1),
                    "sim_travel_time_min": round(sim_tt_min, 3),
                    "sim_speed_mph": round(sim_speed_mph, 2),
                    "free_flow_tt_min": round(ff_tt_min, 3),
                    "diversion_frac": round(diversion_frac, 4),
                }
                downstream_queue = new_q

        # Update mainline excess delay for next interval's diversion choice
        prev_mainline_delay_min = sum(
            max(0.0, step_results[lid]["sim_travel_time_min"] - step_results[lid]["free_flow_tt_min"])
            for lid in mainline_links
        )

        for lid in links_sorted["link_id"]:
            records.append(step_results[lid])

    return pd.DataFrame(records)
