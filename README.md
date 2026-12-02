# Maryland Corridor Operational Digital Twin & 15-Min Traffic Forecast Verification

An end-to-end, reproducible **traffic data engineering, spatial network matching, operational corridor digital twin, and short-term forecast verification** pipeline focused on the **Baltimore Harbor Corridor (I-95 NB mainline + I-895 Harbor Tunnel & MD-295 parallel detours)**.

Designed to demonstrate production-grade workflows for **Transportation Operations, Travel Demand Modeling, Mobility, and Logistics** roles in the US:
- **Config-driven & reproducible**: Switch dates, corridors, or incident scenarios via TOML config and regenerate all metrics, QA tables, and charts with one command.
- **Strict causal forecast verification**: Replays 15-minute observations sequentially (zero future leakage) to forecast 30-minute corridor travel times and benchmarks against a **Persistence Baseline** and **Historical Profile + AR(1)**.
- **License-safe INRIX/RITIS adapter**: Ships with a 100% open, reproducible Maryland sample dataset for public GitHub execution, plus a drop-in adapter (`src/ingest/inrix_adapter.py`) for local licensed **INRIX / RITIS / NPMRDS** CSV exports kept strictly outside Git (`data/local/`).
- **Eclipse SUMO integration**: Includes a fast built-in mesoscopic corridor twin (for instant CI and scenario sweeps) alongside an **Eclipse SUMO XML exporter** (`.nod.xml`, `.edg.xml`, `.rou.xml`, `closingLaneReroute` `.add.xml`, `.sumocfg`).

---

## Architecture

```mermaid
flowchart LR
    A["15-Min Observations<br/>(Open MD Sample / Local INRIX)"] --> B["Ingest & QA<br/>(Imputation, Clipping)"]
    C["Corridor Network<br/>(I-95 NB, I-895, MD-295)"] --> D["Spatial Link Matcher<br/>(Distance + Bearing + Road QA)"]
    B --> D
    E["Incident / Closure Log<br/>(WZDX / CHART Schema)"] --> F["Operational Corridor Twin<br/>(BPR + Queue Spillback + Logit Detour)"]
    D --> F
    F --> G["SUMO XML Exporter<br/>(.nod/.edg/.rou/.add)"]
    F --> H["15-Min Rolling Forecast Eval<br/>(30-Min Horizon vs Persistence & AR1)"]
    H --> I["Validation Report & Charts<br/>(GEH, RMSE, MAPE, Onset/Dissipation)"]
```

---

## Verified Out-of-Sample Results (`incident_closure` — 2024-05-15)

Scenario: **2-lane closure on I-95 NB approaching Fort McHenry Tunnel (`15:00–17:15`)** with queue spillback and dynamic diversion onto **I-895 NB** and **MD-295 NB**.

### 30-Minute Rolling Forecast Verification (All Corridors)

| Model | MAE (min) | RMSE (min) | MAPE (%) | Skill vs. Persistence (%) |
|---|---:|---:|---:|---:|
| Persistence Baseline (current speed holds) | 0.230 | 0.637 | 2.86% | 0.0% |
| Historical Profile + AR(1) | 0.239 | 0.657 | 2.79% | -3.18% |
| **Digital Twin Hybrid (Live Assimilation)** | **0.151** | **0.517** | **1.68%** | **+18.89%** |

### Corridor-Level Detour & Congestion Timing Accuracy

| Corridor | Role | Twin RMSE (min) | Persistence RMSE (min) | Skill (%) | Onset Error (min) | Dissipation Error (min) |
|---|---|---:|---:|---:|---:|---:|
| `mainline_i95_nb` | Mainline | 0.883 | 1.074 | +17.75% | 15.0 | -30.0 |
| `detour_i895_nb` | Detour | 0.110 | 0.209 | +47.29% | N/A | N/A |
| `detour_md295_nb` | Detour | 0.091 | 0.140 | +34.87% | N/A | N/A |

- **Calibration Quality**: Mean GEH = `0.80` (`98.3%` of 15-min intervals with GEH < 5.0), Corridor Travel Time MAPE = `1.76%`.
- **Spatial Matching QA**: `9/10` sensors matched (mean snap distance `24.89 m`, mean bearing diff `2.28°`); `1` opposite-direction sensor automatically flagged and rejected (`bearing_mismatch`).

![Corridor Travel Time Verification](outputs/incident_closure/corridor_travel_time.svg)

![30-Min Forecast RMSE Comparison](outputs/incident_closure/forecast_error_comparison.svg)

---

## Real-World 2024 Maryland DOT Case Studies (`I-695 Outer Loop`)

Validated locally against **real 2024 MDOT CHART roadside detector lane readings** (`Inventory.csv` + 15 lane-level CSVs across 4 consecutive stations: Dulaney Valley Rd → York Rd → Charles St → Falls Rd) and **real `MDOT_CHART_2024.csv` incident logs** (raw files kept strictly outside Git in `data/local/`):

| Scenario | Real MDOT CHART Event | Mean GEH (% < 5) | Twin TT MAPE | Persistence RMSE | Hist+AR(1) RMSE | **Twin Hybrid RMSE (MAPE)** | Key Timing Finding |
|---|---|---:|---:|---:|---:|---:|---|
| **`2024-09-12` Midday Crash** | 3-lane injury crash prior to Exit 25 Charles St (`11:23–12:46`, 83 min) | `3.15` (`85.4%`) | `7.97%` | `1.017 min` | `0.745 min` | **`0.857 min` (`6.55%`)** | **+15.7% skill** vs. Persistence; **`0.0 min` onset error** on shockwave |
| **`2024-06-25` PM Peak Closure** | 3-lane closure at Exit 27A Dulaney Valley Rd (`17:39–20:37`, 178 min) | `2.48` (`87.5%`) | `6.36%` | `0.523 min` | `0.714 min` | **`0.636 min` (`5.50%`)** | Outperforms Hist+AR(1); **`-15.0 min` dissipation error** (1 interval) |

> **Engineering Takeaway:** On the shorter, sharp midday shockwave (`2024-09-12`), the physical digital twin beats Persistence by **+15.7%** with **0-minute onset error**. On the prolonged 3-hour PM-peak closure (`2024-06-25`), speeds stay flat at 16–18 mph for nearly 3 hours so Persistence is tough to beat on steady-state RMSE, yet the Digital Twin still passes FHWA calibration (**87.5% GEH < 5.0**), beats Historical+AR(1), and predicts queue clearance within **15 minutes**.

![Real 2024-09-12 MDOT I-695 Midday Crash](outputs/mdot_i695_real_2024_09_12/corridor_travel_time.svg)

![Real 2024-06-25 MDOT I-695 PM Peak Closure](outputs/mdot_i695_real_2024_06_25/corridor_travel_time.svg)

---

## Quickstart (One-Command Reproducibility)

```bash
# 1. Create virtual environment & install
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# 2. Run out-of-sample incident lane-closure validation
python -m src.cli run --config configs/incident_closure.toml

# 3. Run normal-day calibration scenario
python -m src.cli run --config configs/normal_day.toml

# 4. Export Eclipse SUMO scenario files (.nod/.edg/.rou/.add/.sumocfg)
python -m src.cli export-sumo --config configs/incident_closure.toml

# 5. Run unit & integration tests
pytest -v
```

Or simply use the `Makefile`:
```bash
make run-all
make sumo-export
make test
```

---

## Using Local Licensed Maryland INRIX / RITIS Data

Raw proprietary datasets (INRIX, RITIS, NPMRDS) are **never committed** to this repository (enforced via `.gitignore` on `data/local/*`). To run the exact same pipeline on your local Maryland INRIX/RITIS exports:

1. Place your CSV exports in `data/local/inrix/`:
   - `TMC_Identification.csv`
   - `Readings_15min.csv` (5-min or 15-min probe/detector readings; automatically resampled to 15-min bins and filtered by `min_confidence_score`)
   - `Normal_Profile_15min.csv` (optional historical weekday profile)
   - `Incidents.csv` (optional MDOT CHART / WZDX incident log)
2. Edit `configs/inrix_local_example.toml` with your target date and corridor parameters.
3. Run:
   ```bash
   python -m src.cli run --config configs/inrix_local_example.toml
   ```

---

## Repository Structure

```text
md-corridor-digital-twin/
├── configs/
│   ├── normal_day.toml               # Normal weekday calibration scenario
│   ├── incident_closure.toml         # 2-lane closure validation scenario
│   └── inrix_local_example.toml      # Drop-in config for local INRIX/RITIS CSVs
├── data/
│   ├── sample/                       # Open, reproducible Maryland corridor sample CSVs
│   └── local/                        # Gitignored directory for proprietary INRIX/RITIS data
├── src/
│   ├── ingest/                       # Open loader, QA imputation, INRIX/RITIS adapter
│   ├── matching/                     # Distance + bearing + road-name spatial matcher & QA
│   ├── simulation/                   # 15-min corridor digital twin & SUMO XML exporter
│   ├── evaluation/                   # GEH, RMSE/MAPE/Skill, congestion onset/dissipation
│   ├── reporting/                    # Automated Markdown reports, JSON summaries, SVG charts
│   └── cli.py                        # Single-command CLI entrypoint
├── outputs/                          # Generated validation reports, metrics, SVG plots, SUMO XML
├── tests/                            # Pytest suite (matching, INRIX adapter, causality, E2E)
└── .github/workflows/ci.yml          # Automated GitHub Actions CI
```
