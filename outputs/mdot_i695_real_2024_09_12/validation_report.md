# Validation Report: `mdot_i695_real_2024_09_12` (2024-09-12)

**Corridor:** Baltimore Beltway I-695 Outer Loop (Dulaney Valley Rd to Falls Rd)  
**Description:** Real 2024 MDOT CHART 3-lane injury crash on I-695 Outer Loop prior to Exit 25 Charles St (11:23-12:46) validated against 4 roadside detector stations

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

- **Mean GEH Statistic:** `2.98` (`86.5%` of intervals with GEH < 5.0)
- **Corridor Travel Time MAPE:** `7.92%` (RMSE `1.069 min`)

## 3. Rolling 30-Minute Forecast Verification (No Future Leakage)

| Model | MAE (min) | RMSE (min) | MAPE (%) | Skill vs. Persistence (%) |
|---|---:|---:|---:|---:|
| Persistence Baseline | 0.571 | 1.017 | 8.13% | 0.0% |
| Historical Profile + AR(1) | 0.47 | 0.745 | 7.02% | 26.75% |
| **Digital Twin Hybrid** | **0.49** | **0.857** | **6.69%** | **15.7%** |

## 4. Corridor-Level Detour & Congestion Timing Accuracy

| Corridor | Role | Twin RMSE (min) | Persistence RMSE (min) | Skill (%) | Onset Error (min) | Dissipation Error (min) |
|---|---|---:|---:|---:|---:|---:|
| `mainline_i695_ol` | mainline | 0.857 | 1.017 | 15.7% | 0.0 | -495.0 |

## 5. Visual Diagnostics

![Corridor Travel Time Verification](corridor_travel_time.svg)

![30-Min Forecast RMSE Comparison](forecast_error_comparison.svg)
