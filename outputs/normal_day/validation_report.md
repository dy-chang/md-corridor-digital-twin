# Validation Report: `normal_day` (2024-05-08)

**Corridor:** Baltimore Harbor Corridor (I-95 NB / I-895 / MD-295)  
**Description:** Normal weekday calibration on Baltimore I-95 NB mainline and I-895 / MD-295 parallel detour corridors

## 1. Data Ingestion & Spatial Matching QA

| Metric | Value |
|---|---|
| Rows Loaded | 864 |
| Observation Completeness | 99.42% |
| Missing Speed Readings Imputed | 5 |
| Sensors Matched / Total | 9 / 10 (90.0%) |
| Links Covered | 9 / 9 |
| Mean Snap Distance | 24.89 m |
| Mean Bearing Alignment Diff | 2.28 deg |

## 2. Digital Twin Calibration (15-Minute Corridor State)

- **Mean GEH Statistic:** `0.0` (`100.0%` of intervals with GEH < 5.0)
- **Corridor Travel Time MAPE:** `0.92%` (RMSE `0.077 min`)

## 3. Rolling 30-Minute Forecast Verification (No Future Leakage)

| Model | MAE (min) | RMSE (min) | MAPE (%) | Skill vs. Persistence (%) |
|---|---:|---:|---:|---:|
| Persistence Baseline | 0.106 | 0.127 | 1.56% | 0.0% |
| Historical Profile + AR(1) | 0.0 | 0.0 | 0.0% | 100.0% |
| **Digital Twin Hybrid** | **0.066** | **0.081** | **0.99%** | **36.09%** |

## 4. Corridor-Level Detour & Congestion Timing Accuracy

| Corridor | Role | Twin RMSE (min) | Persistence RMSE (min) | Skill (%) | Onset Error (min) | Dissipation Error (min) |
|---|---|---:|---:|---:|---:|---:|
| `detour_i895_nb` | detour | 0.085 | 0.128 | 33.41% | N/A | N/A |
| `detour_md295_nb` | detour | 0.09 | 0.133 | 32.0% | N/A | N/A |
| `mainline_i95_nb` | mainline | 0.066 | 0.12 | 45.25% | N/A | N/A |

## 5. Visual Diagnostics

![Corridor Travel Time Verification](corridor_travel_time.svg)

![30-Min Forecast RMSE Comparison](forecast_error_comparison.svg)
