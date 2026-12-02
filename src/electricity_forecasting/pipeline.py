"""Prepare the local energy and weather CSV files for forecasting."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd


def _require_columns(frame: pd.DataFrame, required: set[str], source: str) -> None:
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"{source} is missing required columns: {', '.join(sorted(missing))}")


def prepare_energy(frame: pd.DataFrame) -> pd.DataFrame:
    """Convert 15-minute eCO2mix records to hourly mean consumption in MW."""
    _require_columns(frame, {"date_heure", "consommation"}, "Energy data")
    energy = frame.loc[:, ["date_heure", "consommation"]].copy()
    energy["timestamp"] = pd.to_datetime(energy.pop("date_heure"), utc=True, errors="coerce")
    if energy["timestamp"].isna().any():
        raise ValueError("Energy data contains invalid timestamps")

    energy["consumption_mw"] = pd.to_numeric(energy.pop("consommation"), errors="coerce")
    energy = energy.drop_duplicates(subset="timestamp", keep="last")
    energy["timestamp"] = energy["timestamp"].dt.floor("h")
    return (
        energy.groupby("timestamp", as_index=False)
        .agg(consumption_mw=("consumption_mw", "mean"))
        .sort_values("timestamp")
        .reset_index(drop=True)
    )


def prepare_weather(frame: pd.DataFrame) -> pd.DataFrame:
    """Normalize weather timestamps to UTC and remove duplicate observations."""
    _require_columns(frame, {"date", "temperature_2m"}, "Weather data")
    weather = frame.loc[:, ["date", "temperature_2m"]].copy()
    weather["timestamp"] = pd.to_datetime(weather.pop("date"), utc=True, errors="coerce")
    if weather["timestamp"].isna().any():
        raise ValueError("Weather data contains invalid timestamps")

    weather["temperature_2m"] = pd.to_numeric(weather["temperature_2m"], errors="coerce")
    return (
        weather.drop_duplicates(subset="timestamp", keep="last")
        .sort_values("timestamp")
        .reset_index(drop=True)
    )


def build_dataset(energy_frame: pd.DataFrame, weather_frame: pd.DataFrame) -> pd.DataFrame:
    """Build the hourly training table and interpolate only short interior gaps."""
    energy = prepare_energy(energy_frame)
    weather = prepare_weather(weather_frame)
    if energy.empty or weather.empty:
        raise ValueError("Energy and weather data must both contain records")

    dataset = energy.merge(weather, on="timestamp", how="left", validate="one_to_one")
    dataset["temperature_2m"] = dataset["temperature_2m"].interpolate(limit=2, limit_area="inside")
    return dataset


def create_quality_report(
    dataset: pd.DataFrame, max_missing_fraction: float = 0.1
) -> dict[str, object]:
    """Summarize data quality and report whether the dataset passes its checks."""
    if dataset.empty:
        raise ValueError("The processed dataset is empty")
    _require_columns(dataset, {"timestamp", "consumption_mw", "temperature_2m"}, "Processed data")

    timestamps = pd.to_datetime(dataset["timestamp"], utc=True, errors="coerce")
    missing_fraction = float(dataset["temperature_2m"].isna().mean())
    invalid_consumption = int(
        (dataset["consumption_mw"].isna() | (dataset["consumption_mw"] < 0)).sum()
    )
    report: dict[str, object] = {
        "rows": len(dataset),
        "start": timestamps.min().isoformat(),
        "end": timestamps.max().isoformat(),
        "missing_temperature_fraction": missing_fraction,
        "invalid_consumption_rows": invalid_consumption,
        "duplicate_timestamps": int(timestamps.duplicated().sum()),
        "passed": invalid_consumption == 0
        and missing_fraction <= max_missing_fraction
        and timestamps.notna().all()
        and not timestamps.duplicated().any(),
    }
    return report


def run_pipeline(energy_path: Path, weather_path: Path, output_dir: Path) -> tuple[Path, Path]:
    """Read the local CSV sources and write the processed Parquet and quality report."""
    energy_frame = pd.read_csv(energy_path)
    weather_frame = pd.read_csv(weather_path)
    dataset = build_dataset(energy_frame, weather_frame)
    report = create_quality_report(dataset)

    output_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = output_dir / "consumption_weather.parquet"
    report_path = output_dir / "quality_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    if not report["passed"]:
        raise ValueError(f"Data quality checks failed; see {report_path}: {report}")
    dataset.to_parquet(parquet_path, index=False)
    return parquet_path, report_path


def main() -> None:
    repository_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--energy",
        type=Path,
        default=repository_root / "data" / "eco2mix_data.csv",
    )
    parser.add_argument(
        "--weather",
        type=Path,
        default=repository_root / "data" / "weather_data.csv",
    )
    parser.add_argument("--output-dir", type=Path, default=repository_root / "data" / "processed")
    args = parser.parse_args()

    parquet_path, report_path = run_pipeline(args.energy, args.weather, args.output_dir)
    print(f"Processed dataset: {parquet_path}")
    print(f"Quality report: {report_path}")


if __name__ == "__main__":
    main()
