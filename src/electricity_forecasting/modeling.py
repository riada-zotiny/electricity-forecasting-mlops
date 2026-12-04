"""Baseline forecasting models and chronological evaluation helpers."""

from __future__ import annotations

import numpy as np
import pandas as pd

WEEKLY_LAG = 24 * 7


def evaluate_weekly_baseline(
    dataset: pd.DataFrame, test_size: int = WEEKLY_LAG
) -> tuple[pd.DataFrame, dict[str, float]]:
    """Evaluate a rolling one-hour-ahead forecast using the value from one week earlier."""
    required = {"timestamp", "consumption_mw"}
    missing = required.difference(dataset.columns)
    if missing:
        raise ValueError(f"Dataset is missing required columns: {', '.join(sorted(missing))}")
    if isinstance(test_size, bool) or not isinstance(test_size, int) or test_size < 1:
        raise ValueError("test_size must be a positive integer")
    if len(dataset) < WEEKLY_LAG + test_size:
        raise ValueError(f"Dataset must contain at least {WEEKLY_LAG + test_size} rows")

    frame = dataset.loc[:, ["timestamp", "consumption_mw"]].copy()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce")
    frame["consumption_mw"] = pd.to_numeric(frame["consumption_mw"], errors="coerce")
    if frame["timestamp"].isna().any():
        raise ValueError("Dataset contains invalid timestamps")
    if frame["consumption_mw"].isna().any() or not np.isfinite(frame["consumption_mw"]).all():
        raise ValueError("Dataset contains invalid consumption values")

    frame = frame.sort_values("timestamp").reset_index(drop=True)
    if frame["timestamp"].duplicated().any():
        raise ValueError("Dataset contains duplicate timestamps")
    if not frame["timestamp"].diff().dropna().eq(pd.Timedelta(hours=1)).all():
        raise ValueError("Dataset timestamps must be continuous and hourly")

    test_start = len(frame) - test_size
    actual = frame.loc[test_start:, "consumption_mw"].to_numpy(dtype=float)
    predicted = frame.loc[
        test_start - WEEKLY_LAG : len(frame) - WEEKLY_LAG - 1, "consumption_mw"
    ].to_numpy(dtype=float)
    errors = predicted - actual
    nonzero_actual = actual != 0
    mape = (
        float(np.mean(np.abs(errors[nonzero_actual] / actual[nonzero_actual])) * 100)
        if nonzero_actual.any()
        else 0.0
    )
    predictions = pd.DataFrame(
        {
            "timestamp": frame.loc[test_start:, "timestamp"].to_numpy(),
            "actual_mw": actual,
            "predicted_mw": predicted,
        }
    )
    metrics = {
        "mae_mw": float(np.mean(np.abs(errors))),
        "rmse_mw": float(np.sqrt(np.mean(np.square(errors)))),
        "mape_percent": mape,
    }
    return predictions, metrics
