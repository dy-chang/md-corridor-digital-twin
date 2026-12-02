# Validation Report: `mdot_i695_real_2024_06_25` (2024-06-25)

**Corridor:** Baltimore Beltway I-695 Outer Loop (Dulaney Valley Rd to Falls Rd)  
**Description:** Real 2024 MDOT CHART PM-peak 3-hour, 3-lane closure on I-695 Outer Loop at Exit 27A Dulaney Valley Rd (17:39-20:37) validated against 4 roadside detector stations

## 1. Data Ingestion & Spatial Matching QA

| Metric | Value |
|---|---|
| Rows Loaded | 384 |
| Observation Completeness | 100.0% |
| Missing Speed Readings Imputed | 0 |
| Sensors Matched / Total | 4 / 4 (100.0%) |
| Links Covered | 4 / 4 |
| Mean Snap Distance | 27.49 m |
| Mean Bearing Alignment Diff | 0.0 deg |

## 2. Digital Twin Calibration (15-Minute Corridor State)

- **Mean GEH Statistic:** `2.48` (`87.5%` of intervals with GEH < 5.0)
- **Corridor Travel Time MAPE:** `6.36%` (RMSE `0.713 min`)

## 3. Rolling 30-Minute Forecast Verification (No Future Leakage)

| Model | MAE (min) | RMSE (min) | MAPE (%) | Skill vs. Persistence (%) |
|---|---:|---:|---:|---:|
| Persistence Baseline | 0.248 | 0.523 | 4.01% | 0.0% |
| Historical Profile + AR(1) | 0.461 | 0.714 | 6.91% | -36.43% |
| **Digital Twin Hybrid** | **0.381** | **0.636** | **5.5%** | **-21.59%** |

## 4. Corridor-Level Detour & Congestion Timing Accuracy

| Corridor | Role | Twin RMSE (min) | Persistence RMSE (min) | Skill (%) | Onset Error (min) | Dissipation Error (min) |
|---|---|---:|---:|---:|---:|---:|
| `mainline_i695_ol` | mainline | 0.636 | 0.523 | -21.59% | 90.0 | -15.0 |

## 5. Visual Diagnostics

![Corridor Travel Time Verification](corridor_travel_time.svg)

![30-Min Forecast RMSE Comparison](forecast_error_comparison.svg)
