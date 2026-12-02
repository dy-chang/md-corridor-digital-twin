# Local Licensed Data Directory (Gitignored)

Place proprietary or licensed Maryland traffic datasets (e.g., **INRIX / RITIS / NPMRDS** exports, **MDOT CHART** restricted extracts) inside `data/local/inrix/`.

Everything inside `data/local/` (except this `README.md`) is excluded via `.gitignore` so raw proprietary data is **never** accidentally pushed to GitHub.

## Expected INRIX / RITIS CSV Columns

1. **Readings CSV** (`Readings_15min.csv`):
   - `tmc_code` (or `detector_id`)
   - `measurement_tstamp` (ISO timestamp or `YYYY-MM-DD HH:MM:SS`)
   - `speed` (mph)
   - `travel_time_minutes` (or `travel_time_seconds`)
   - Optional: `volume`, `reference_speed`, `confidence_score`, `cvalue`

2. **TMC / Detector Metadata CSV** (`TMC_Identification.csv`):
   - `tmc` (or `tmc_code` / `sensor_id`)
   - `road` (road name, e.g., `I-95`)
   - `direction` (e.g., `NORTHBOUND`, `N`, `NB`)
   - `start_latitude`, `start_longitude` (or `latitude`, `longitude`)
   - Optional: `miles`

3. **Run with your local data**:
   ```bash
   python -m src.cli run --config configs/inrix_local_example.toml
   ```

Only aggregated metrics and validation plots in `outputs/` should be shared publicly, in accordance with your data license.
