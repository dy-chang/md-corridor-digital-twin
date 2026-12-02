from __future__ import annotations

import json
from pathlib import Path
from typing import Any
import pandas as pd

from src.config import PipelineConfig
from src.evaluation.rolling_forecast import EvaluationOutput


def _svg_polyline(points: list[tuple[float, float]], color: str, width: float = 2.2, dash: str = "") -> str:
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<polyline fill="none" stroke="{color}" stroke-width="{width}"{dash_attr} points="{pts}" />'


def _render_travel_time_svg(
    forecast_df: pd.DataFrame,
    incidents: pd.DataFrame,
    title: str,
    out_path: Path,
) -> None:
    """Render a crisp 1- or 2-panel SVG comparing Observed vs Persistence vs Digital Twin."""
    corridor_labels = {
        "mainline_i95_nb": "Mainline: I-95 NB (Fort McHenry Corridor)",
        "detour_i895_nb": "Primary Detour: I-895 NB (Harbor Tunnel Thruway)",
        "detour_md295_nb": "Secondary Detour: MD-295 NB (Russell St Corridor)",
        "mainline_i695_ol": "Mainline: I-695 Outer Loop (Dulaney Valley Rd to Falls Rd)",
    }
    preferred_order = ["mainline_i95_nb", "detour_i895_nb", "mainline_i695_ol"]
    present = set(forecast_df["corridor"].unique())
    available = [(c, corridor_labels.get(c, c)) for c in preferred_order if c in present]
    if not available:
        available = [(c, corridor_labels.get(c, c)) for c in list(forecast_df["corridor"].unique())[:2]]

    width, panel_h = 960, 265
    header_h = 104
    panel_gap = 38
    height = header_h + len(available) * (panel_h + panel_gap) + 18
    margin_l, margin_r = 70, 32

    svg_parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<style>text { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }</style>',
        f'<rect width="{width}" height="{height}" fill="#ffffff" rx="8" />',
        # Row 1: Main Title (full width, no legend on this row)
        f'<text x="{margin_l}" y="30" font-size="16" font-weight="700" fill="#0f172a">{title}</text>',
        # Row 2: Subtitle
        f'<text x="{margin_l}" y="50" font-size="12" fill="#475569">30-Minute Rolling Forecast Verification (15-min intervals, strict causal replay)</text>',
        # Row 3: Dedicated Legend Bar with generous horizontal spacing
        f'<rect x="{margin_l}" y="62" width="{width - margin_l - margin_r}" height="28" fill="#f8fafc" stroke="#e2e8f0" stroke-width="1" rx="5" />',
        f'<line x1="{margin_l + 14}" y1="76" x2="{margin_l + 40}" y2="76" stroke="#0f172a" stroke-width="2.6" />',
        f'<text x="{margin_l + 48}" y="80" font-size="11.5" font-weight="600" fill="#0f172a">Observed</text>',
        f'<line x1="{margin_l + 142}" y1="76" x2="{margin_l + 168}" y2="76" stroke="#2563eb" stroke-width="2.6" />',
        f'<text x="{margin_l + 176}" y="80" font-size="11.5" font-weight="600" fill="#2563eb">Digital Twin Hybrid (30-min)</text>',
        f'<line x1="{margin_l + 372}" y1="76" x2="{margin_l + 398}" y2="76" stroke="#dc2626" stroke-width="2.0" stroke-dasharray="5,4" />',
        f'<text x="{margin_l + 406}" y="80" font-size="11.5" font-weight="600" fill="#dc2626">Persistence Baseline</text>',
    ]
    if not incidents.empty:
        svg_parts.extend(
            [
                f'<rect x="{margin_l + 566}" y="70" width="16" height="12" fill="#fee2e2" stroke="#fca5a5" stroke-width="1" rx="2" />',
                f'<text x="{margin_l + 589}" y="80" font-size="11.5" font-weight="600" fill="#b91c1c">Incident / Lane Closure Window</text>',
            ]
        )

    for idx, (cor_id, cor_label) in enumerate(available):
        sub = forecast_df[forecast_df["corridor"] == cor_id].sort_values("target_timestamp").reset_index(drop=True)
        ts = pd.to_datetime(sub["target_timestamp"])
        hours = ts.dt.hour + ts.dt.minute / 60.0

        y_top = header_h + idx * (panel_h + panel_gap)
        plot_w = width - margin_l - margin_r
        plot_h = panel_h - 46

        max_y = max(
            float(sub["obs_tt_min"].max()),
            float(sub["pred_twin_hybrid_min"].max()),
            float(sub["pred_persistence_min"].max()),
        ) * 1.15
        min_y = max(0.0, float(sub["free_flow_tt_min"].min()) * 0.85)
        y_span = max(1.0, max_y - min_y)

        def x_px(h: float) -> float:
            return margin_l + (h / 24.0) * plot_w

        def y_px(v: float) -> float:
            return y_top + 22 + plot_h - ((v - min_y) / y_span) * plot_h

        svg_parts.append(
            f'<text x="{margin_l}" y="{y_top + 13}" font-size="13" font-weight="600" fill="#1e293b">{cor_label}</text>'
        )
        svg_parts.append(
            f'<rect x="{margin_l}" y="{y_top + 22}" width="{plot_w}" height="{plot_h}" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1" />'
        )

        # Shade incident windows (label only major >=30-min closures with collision avoidance)
        if not incidents.empty:
            inc_sorted = incidents.sort_values("start_time")
            last_label_right_x = -1e9
            for _, inc in inc_sorted.iterrows():
                st = pd.to_datetime(inc["start_time"])
                en = pd.to_datetime(inc["end_time"])
                dur_min = (en - st).total_seconds() / 60.0
                sh = st.hour + st.minute / 60.0
                eh = en.hour + en.minute / 60.0
                rx = x_px(sh)
                rw = max(3.0, x_px(eh) - rx)
                lanes_closed = int(inc.get("lanes_closed", 2))
                svg_parts.append(
                    f'<rect x="{rx:.1f}" y="{y_top + 22}" width="{rw:.1f}" height="{plot_h}" fill="#fee2e2" opacity="0.75" />'
                )
                label_x = min(rx + 4.0, margin_l + plot_w - 92.0)
                if dur_min >= 30.0 and label_x >= last_label_right_x + 8.0:
                    svg_parts.append(
                        f'<text x="{label_x:.1f}" y="{y_top + 36}" font-size="10" font-weight="600" fill="#b91c1c">{lanes_closed}-Lane Closure</text>'
                    )
                    last_label_right_x = label_x + 88.0

        # Horizontal gridlines + Y labels
        for step_i in range(5):
            val = min_y + (step_i / 4.0) * y_span
            yp = y_px(val)
            svg_parts.append(
                f'<line x1="{margin_l}" y1="{yp:.1f}" x2="{margin_l + plot_w}" y2="{yp:.1f}" stroke="#e2e8f0" stroke-width="1" />'
            )
            svg_parts.append(
                f'<text x="{margin_l - 8}" y="{yp + 4:.1f}" text-anchor="end" font-size="10.5" fill="#64748b">{val:.1f}m</text>'
            )

        # X axis labels every 3 hours
        for hr in range(0, 25, 3):
            xp = x_px(float(hr))
            svg_parts.append(
                f'<line x1="{xp:.1f}" y1="{y_top + 22 + plot_h}" x2="{xp:.1f}" y2="{y_top + 27 + plot_h}" stroke="#94a3b8" />'
            )
            svg_parts.append(
                f'<text x="{xp:.1f}" y="{y_top + 41 + plot_h}" text-anchor="middle" font-size="10.5" fill="#64748b">{hr:02d}:00</text>'
            )

        # Polylines
        pts_obs = [(x_px(float(h)), y_px(float(v))) for h, v in zip(hours, sub["obs_tt_min"])]
        pts_pers = [(x_px(float(h)), y_px(float(v))) for h, v in zip(hours, sub["pred_persistence_min"])]
        pts_twin = [(x_px(float(h)), y_px(float(v))) for h, v in zip(hours, sub["pred_twin_hybrid_min"])]

        svg_parts.append(_svg_polyline(pts_pers, "#dc2626", width=1.8, dash="5,4"))
        svg_parts.append(_svg_polyline(pts_twin, "#2563eb", width=2.4))
        svg_parts.append(_svg_polyline(pts_obs, "#0f172a", width=2.2))

    svg_parts.append("</svg>")
    out_path.write_text("\n".join(svg_parts), encoding="utf-8")


def _render_error_bar_svg(summary: dict[str, Any], out_path: Path) -> None:
    """Render SVG bar chart comparing 30-minute forecast RMSE across models."""
    overall = summary["overall_forecast"]
    models = [
        ("Persistence Baseline", overall["persistence"]["rmse"], "#dc2626"),
        ("Historical + AR(1)", overall["hist_ar1"]["rmse"], "#f59e0b"),
        ("Digital Twin Hybrid", overall["twin_hybrid"]["rmse"], "#2563eb"),
    ]
    width, height = 640, 240
    max_val = max(m[1] for m in models) * 1.25 or 1.0
    bar_w, gap, start_x, base_y, plot_h = 120, 60, 90, 190, 120

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<style>text { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }</style>',
        f'<rect width="{width}" height="{height}" fill="#ffffff" rx="8" />',
        '<text x="30" y="30" font-size="15" font-weight="700" fill="#0f172a">30-Minute Forecast RMSE Comparison (Lower is Better)</text>',
        f'<line x1="60" y1="{base_y}" x2="{width - 30}" y2="{base_y}" stroke="#94a3b8" stroke-width="1.2" />',
    ]

    for i, (label, val, color) in enumerate(models):
        x = start_x + i * (bar_w + gap)
        h = (val / max_val) * plot_h
        y = base_y - h
        parts.append(f'<rect x="{x}" y="{y:.1f}" width="{bar_w}" height="{h:.1f}" fill="{color}" rx="4" />')
        parts.append(
            f'<text x="{x + bar_w / 2:.1f}" y="{y - 8:.1f}" text-anchor="middle" font-size="12" font-weight="700" fill="#0f172a">{val:.2f} min</text>'
        )
        parts.append(
            f'<text x="{x + bar_w / 2:.1f}" y="{base_y + 20}" text-anchor="middle" font-size="11" fill="#334155">{label}</text>'
        )

    parts.append("</svg>")
    out_path.write_text("\n".join(parts), encoding="utf-8")


def build_reports(
    cfg: PipelineConfig,
    ingest_qa: dict[str, Any],
    matching_qa: dict[str, Any],
    eval_out: EvaluationOutput,
    incidents: pd.DataFrame,
) -> dict[str, Path]:
    out_dir = cfg.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    # Save CSVs & JSON
    ts_path = out_dir / "corridor_timeseries.csv"
    fc_path = out_dir / "rolling_forecasts_30min.csv"
    json_path = out_dir / "metrics_summary.json"
    tt_svg_path = out_dir / "corridor_travel_time.svg"
    err_svg_path = out_dir / "forecast_error_comparison.svg"
    md_path = out_dir / "validation_report.md"

    eval_out.corridor_timeseries.to_csv(ts_path, index=False)
    eval_out.forecast_table.to_csv(fc_path, index=False)

    full_payload = {
        "scenario": {
            "name": cfg.scenario.name,
            "date": cfg.scenario.date,
            "corridor_name": cfg.scenario.corridor_name,
            "description": cfg.scenario.description,
        },
        "ingest_qa": ingest_qa,
        "matching_qa": matching_qa,
        "evaluation": eval_out.summary,
    }
    json_path.write_text(json.dumps(full_payload, indent=2), encoding="utf-8")

    # Charts
    _render_travel_time_svg(
        eval_out.forecast_table,
        incidents,
        title=f"{cfg.scenario.corridor_name} — {cfg.scenario.date}",
        out_path=tt_svg_path,
    )
    _render_error_bar_svg(eval_out.summary, out_path=err_svg_path)

    # Markdown summary report
    ov = eval_out.summary["overall_forecast"]
    cal = eval_out.summary["calibration"]
    lines = [
        f"# Validation Report: `{cfg.scenario.name}` ({cfg.scenario.date})",
        "",
        f"**Corridor:** {cfg.scenario.corridor_name}  ",
        f"**Description:** {cfg.scenario.description}",
        "",
        "## 1. Data Ingestion & Spatial Matching QA",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Rows Loaded | {ingest_qa['rows_loaded']} |",
        f"| Observation Completeness | {ingest_qa['completeness_pct']}% |",
        f"| Missing Speed Readings Imputed | {ingest_qa['missing_speed_imputed']} |",
        f"| Sensors Matched / Total | {matching_qa['matched_sensors']} / {matching_qa['total_sensors']} ({matching_qa['match_rate_pct']}%) |",
        f"| Links Covered | {matching_qa['links_covered']} / {matching_qa['total_links']} |",
        f"| Mean Snap Distance | {matching_qa['mean_snap_distance_m']} m |",
        f"| Mean Bearing Alignment Diff | {matching_qa['mean_bearing_diff_deg']} deg |",
        "",
        "## 2. Digital Twin Calibration (15-Minute Corridor State)",
        "",
        f"- **Mean GEH Statistic:** `{cal['mean_geh']}` (`{cal['pct_geh_under_5']}%` of intervals with GEH < 5.0)",
        f"- **Corridor Travel Time MAPE:** `{cal['corridor_tt_metrics']['mape_pct']}%` (RMSE `{cal['corridor_tt_metrics']['rmse']} min`)",
        "",
        "## 3. Rolling 30-Minute Forecast Verification (No Future Leakage)",
        "",
        "| Model | MAE (min) | RMSE (min) | MAPE (%) | Skill vs. Persistence (%) |",
        "|---|---:|---:|---:|---:|",
        f"| Persistence Baseline | {ov['persistence']['mae']} | {ov['persistence']['rmse']} | {ov['persistence']['mape_pct']}% | 0.0% |",
        f"| Historical Profile + AR(1) | {ov['hist_ar1']['mae']} | {ov['hist_ar1']['rmse']} | {ov['hist_ar1']['mape_pct']}% | {ov['hist_ar1']['skill_vs_persistence_pct']}% |",
        f"| **Digital Twin Hybrid** | **{ov['twin_hybrid']['mae']}** | **{ov['twin_hybrid']['rmse']}** | **{ov['twin_hybrid']['mape_pct']}%** | **{ov['twin_hybrid']['skill_vs_persistence_pct']}%** |",
        "",
        "## 4. Corridor-Level Detour & Congestion Timing Accuracy",
        "",
        "| Corridor | Role | Twin RMSE (min) | Persistence RMSE (min) | Skill (%) | Onset Error (min) | Dissipation Error (min) |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for cor_id, info in eval_out.summary["by_corridor"].items():
        tm = info["congestion_timing_twin"]
        onset_str = f"{tm['onset_error_min']}" if tm["onset_error_min"] is not None else "N/A"
        diss_str = f"{tm['dissipation_error_min']}" if tm["dissipation_error_min"] is not None else "N/A"
        lines.append(
            f"| `{cor_id}` | {info['corridor_role']} | {info['twin_hybrid']['rmse']} | "
            f"{info['persistence']['rmse']} | {info['twin_hybrid']['skill_vs_persistence_pct']}% | "
            f"{onset_str} | {diss_str} |"
        )

    lines.extend(
        [
            "",
            "## 5. Visual Diagnostics",
            "",
            "![Corridor Travel Time Verification](corridor_travel_time.svg)",
            "",
            "![30-Min Forecast RMSE Comparison](forecast_error_comparison.svg)",
            "",
        ]
    )
    md_path.write_text("\n".join(lines), encoding="utf-8")

    return {
        "timeseries": ts_path,
        "forecasts": fc_path,
        "metrics_json": json_path,
        "report_md": md_path,
        "travel_time_svg": tt_svg_path,
        "error_bar_svg": err_svg_path,
    }
