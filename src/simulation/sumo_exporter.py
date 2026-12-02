"""Export corridor network, 15-minute demand flows, and lane-closure rerouters to Eclipse SUMO XML."""

from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET
import pandas as pd


def _latlon_to_local_xy(
    lat: float, lon: float, ref_lat: float, ref_lon: float
) -> tuple[float, float]:
    import math

    x = (lon - ref_lon) * 111_320.0 * math.cos(math.radians(ref_lat))
    y = (lat - ref_lat) * 111_132.0
    return round(x, 2), round(y, 2)


def export_sumo_scenario(
    links: pd.DataFrame,
    baseline_demand: pd.DataFrame,
    incidents: pd.DataFrame,
    out_dir: Path,
    interval_minutes: int = 15,
) -> Path:
    """Generate SUMO-ready .nod.xml, .edg.xml, .rou.xml, closure .add.xml, and .sumocfg."""
    sumo_dir = out_dir / "sumo"
    sumo_dir.mkdir(parents=True, exist_ok=True)

    ref_lat = float(links["start_lat"].min())
    ref_lon = float(links["start_lon"].min())

    # 1. Nodes & Edges XML
    nodes_root = ET.Element("nodes")
    edges_root = ET.Element("edges")
    seen_nodes: set[str] = set()

    for _, row in links.sort_values(["corridor", "sequence"]).iterrows():
        lid = str(row["link_id"])
        corridor = str(row["corridor"])
        seq = int(row["sequence"])
        from_id = f"{corridor}_N{seq - 1}"
        to_id = f"{corridor}_N{seq}"

        if from_id not in seen_nodes:
            fx, fy = _latlon_to_local_xy(
                float(row["start_lat"]), float(row["start_lon"]), ref_lat, ref_lon
            )
            ET.SubElement(nodes_root, "node", id=from_id, x=str(fx), y=str(fy), type="priority")
            seen_nodes.add(from_id)
        if to_id not in seen_nodes:
            tx, ty = _latlon_to_local_xy(
                float(row["end_lat"]), float(row["end_lon"]), ref_lat, ref_lon
            )
            ET.SubElement(nodes_root, "node", id=to_id, x=str(tx), y=str(ty), type="priority")
            seen_nodes.add(to_id)

        speed_mps = round(float(row["free_flow_mph"]) * 0.44704, 2)
        ET.SubElement(
            edges_root,
            "edge",
            id=lid,
            **{"from": from_id, "to": to_id},
            numLanes=str(int(row["lanes"])),
            speed=str(speed_mps),
        )

    ET.indent(nodes_root, space="  ")
    ET.indent(edges_root, space="  ")
    ET.ElementTree(nodes_root).write(sumo_dir / "corridor.nod.xml", encoding="utf-8", xml_declaration=True)
    ET.ElementTree(edges_root).write(sumo_dir / "corridor.edg.xml", encoding="utf-8", xml_declaration=True)

    # 2. 15-Minute Demand Flows (.rou.xml)
    routes_root = ET.Element("routes")
    ET.SubElement(routes_root, "vType", id="passenger", accel="2.6", decel="4.5", length="5.0", maxSpeed="31.0")

    for corridor, grp in links.sort_values(["corridor", "sequence"]).groupby("corridor"):
        edge_list = " ".join(grp["link_id"].tolist())
        ET.SubElement(routes_root, "route", id=f"route_{corridor}", edges=edge_list)
        first_link = str(grp.iloc[0]["link_id"])
        cor_dem = baseline_demand[baseline_demand["link_id"] == first_link].sort_values("timestamp")
        for idx, (_, drow) in enumerate(cor_dem.iterrows()):
            begin_s = idx * interval_minutes * 60
            end_s = (idx + 1) * interval_minutes * 60
            ET.SubElement(
                routes_root,
                "flow",
                id=f"flow_{corridor}_{idx:02d}",
                type="passenger",
                route=f"route_{corridor}",
                begin=str(begin_s),
                end=str(end_s),
                vehsPerHour=str(round(float(drow["base_volume_vph"]), 1)),
            )

    ET.indent(routes_root, space="  ")
    ET.ElementTree(routes_root).write(sumo_dir / "demand_15min.rou.xml", encoding="utf-8", xml_declaration=True)

    # 3. Lane Closure / Rerouter Additional File (.add.xml)
    add_root = ET.Element("additional")
    if not incidents.empty:
        day_start = pd.to_datetime(baseline_demand["timestamp"].min())
        for _, inc in incidents.iterrows():
            inc_id = str(inc["incident_id"])
            lid = str(inc["link_id"])
            begin_s = max(0, int((pd.to_datetime(inc["start_time"]) - day_start).total_seconds()))
            end_s = max(begin_s + 900, int((pd.to_datetime(inc["end_time"]) - day_start).total_seconds()))
            lanes_closed = int(inc["lanes_closed"])

            rerouter = ET.SubElement(add_root, "rerouter", id=f"rr_{inc_id}", edges=lid)
            interval = ET.SubElement(rerouter, "interval", begin=str(begin_s), end=str(end_s))
            for lane_idx in range(lanes_closed):
                ET.SubElement(
                    interval,
                    "closingLaneReroute",
                    id=f"{lid}_{lane_idx}",
                    disallow="all",
                )

    ET.indent(add_root, space="  ")
    ET.ElementTree(add_root).write(sumo_dir / "closures.add.xml", encoding="utf-8", xml_declaration=True)

    # 4. SUMO Configuration (.sumocfg)
    cfg_root = ET.Element("configuration")
    inp = ET.SubElement(cfg_root, "input")
    ET.SubElement(inp, "net-file", value="corridor.net.xml")
    ET.SubElement(inp, "route-files", value="demand_15min.rou.xml")
    ET.SubElement(inp, "additional-files", value="closures.add.xml")
    time_el = ET.SubElement(cfg_root, "time")
    ET.SubElement(time_el, "begin", value="0")
    ET.SubElement(time_el, "end", value="86400")
    ET.indent(cfg_root, space="  ")
    ET.ElementTree(cfg_root).write(sumo_dir / "scenario.sumocfg", encoding="utf-8", xml_declaration=True)

    return sumo_dir
