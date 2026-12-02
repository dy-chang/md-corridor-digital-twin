# Validation Report: `incident_closure` (2024-05-15)

**Corridor:** Baltimore Harbor Corridor (I-95 NB / I-895 / MD-295)  
**Description:** Out-of-sample validation on afternoon 2-lane closure on I-95 NB (Fort McHenry Tunnel approach) with detour spillover onto I-895 & MD-295

## 1. Data Ingestion & Spatial Matching QA

| Metric | Value |
|---|---|
| Rows Loaded | 864 |
| Observation Completeness | 98.73% |
| Missing Speed Readings Imputed | 11 |
| Sensors Matched / Total | 9 / 10 (90.0%) |
| Links Covered | 9 / 9 |
| Mean Snap Distance | 24.89 m |
| Mean Bearing Alignment Diff | 2.28 deg |

## 2. Digital Twin Calibration (15-Minute Corridor State)

- **Mean GEH Statistic:** `0.8` (`98.3%` of intervals with GEH < 5.0)
- **Corridor Travel Time MAPE:** `1.76%` (RMSE `0.629 min`)

## 3. Rolling 30-Minute Forecast Verification (No Future Leakage)

| Model | MAE (min) | RMSE (min) | MAPE (%) | Skill vs. Persistence (%) |
|---|---:|---:|---:|---:|
| Persistence Baseline | 0.23 | 0.637 | 2.86% | 0.0% |
| Historical Profile + AR(1) | 0.239 | 0.657 | 2.79% | -3.18% |
| **Digital Twin Hybrid** | **0.151** | **0.517** | **1.68%** | **18.89%** |

## 4. Corridor-Level Detour & Congestion Timing Accuracy

| Corridor | Role | Twin RMSE (min) | Persistence RMSE (min) | Skill (%) | Onset Error (min) | Dissipation Error (min) |
|---|---|---:|---:|---:|---:|---:|
| `detour_i895_nb` | detour | 0.11 | 0.209 | 47.29% | N/A | N/A |
| `detour_md295_nb` | detour | 0.091 | 0.14 | 34.87% | N/A | N/A |
| `mainline_i95_nb` | mainline | 0.883 | 1.074 | 17.75% | 15.0 | -30.0 |

## 5. Visual Diagnostics

![Corridor Travel Time Verification](corridor_travel_time.svg)

![30-Min Forecast RMSE Comparison](forecast_error_comparison.svg)
