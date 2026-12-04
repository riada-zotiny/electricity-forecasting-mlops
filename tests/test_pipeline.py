import json

import pandas as pd
import pytest

from electricity_forecasting.modeling import evaluate_weekly_baseline
from electricity_forecasting.pipeline import (
    build_dataset,
    create_quality_report,
    prepare_energy,
    run_pipeline,
)


def test_prepare_energy_aggregates_quarter_hourly_records_to_hourly_mean():
    frame = pd.DataFrame(
        {
            "date_heure": [
                "2026-11-01T00:00:00+00:00",
                "2026-11-01T00:15:00+00:00",
                "2026-11-01T00:30:00+00:00",
                "2026-11-01T00:45:00+00:00",
            ],
            "consommation": ["100", "200", "300", "400"],
        }
    )

    result = prepare_energy(frame)

    assert len(result) == 1
    assert result.loc[0, "consumption_mw"] == 250
    assert str(result.loc[0, "timestamp"].tz) == "UTC"


def test_build_dataset_interpolates_short_interior_weather_gap():
    energy = pd.DataFrame(
        {
            "date_heure": [f"2026-11-01T0{hour}:00:00+00:00" for hour in range(3)],
            "consommation": [100, 110, 120],
        }
    )
    weather = pd.DataFrame(
        {
            "date": [
                "2026-11-01 00:00",
                "2026-11-01 01:00",
                "2026-11-01 02:00",
            ],
            "temperature_2m": [10, None, 14],
        }
    )

    result = build_dataset(energy, weather)

    assert result["temperature_2m"].tolist() == [10, 12, 14]


def test_quality_report_fails_when_missing_weather_exceeds_threshold():
    dataset = pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-11-01", periods=2, freq="h", tz="UTC"),
            "consumption_mw": [100, 110],
            "temperature_2m": [None, None],
        }
    )

    assert create_quality_report(dataset)["passed"] is False


def test_build_dataset_rejects_invalid_energy_timestamps():
    energy = pd.DataFrame({"date_heure": ["not-a-time"], "consommation": [100]})
    weather = pd.DataFrame({"date": ["2026-11-01 00:00"], "temperature_2m": [10]})

    with pytest.raises(ValueError, match="invalid timestamps"):
        build_dataset(energy, weather)


def test_pipeline_saves_failed_quality_report(tmp_path):
    energy_path = tmp_path / "energy.csv"
    weather_path = tmp_path / "weather.csv"
    output_dir = tmp_path / "output"
    pd.DataFrame(
        {
            "date_heure": ["2026-11-01T00:00:00+00:00"],
            "consommation": [100],
        }
    ).to_csv(energy_path, index=False)
    pd.DataFrame({"date": ["2026-11-01 00:00"], "temperature_2m": [None]}).to_csv(
        weather_path, index=False
    )

    with pytest.raises(ValueError, match="Data quality checks failed"):
        run_pipeline(energy_path, weather_path, output_dir)

    report = json.loads((output_dir / "quality_report.json").read_text(encoding="utf-8"))
    assert report["passed"] is False


def test_weekly_baseline_evaluates_latest_rows_against_previous_week():
    dataset = pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-01-01", periods=24 * 8, freq="h", tz="UTC"),
            "consumption_mw": range(24 * 8),
        }
    )

    predictions, metrics = evaluate_weekly_baseline(dataset, test_size=24)

    assert len(predictions) == 24
    assert predictions["actual_mw"].tolist() == list(range(24 * 7, 24 * 8))
    assert predictions["predicted_mw"].tolist() == list(range(24))
    assert metrics["mae_mw"] == 168
    assert metrics["rmse_mw"] == 168


def test_weekly_baseline_rejects_missing_hours():
    dataset = pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-01-01", periods=24 * 15, freq="h", tz="UTC"),
            "consumption_mw": range(24 * 15),
        }
    ).drop(index=100)

    with pytest.raises(ValueError, match="continuous and hourly"):
        evaluate_weekly_baseline(dataset, test_size=24)
