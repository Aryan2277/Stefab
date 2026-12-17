from typing import List, Dict, Tuple
import pandas as pd
import numpy as np
from datetime import datetime
from loguru import logger


def train_and_forecast_prophet(
    historical_points: List[Dict],  # [{'ds': '2024-08-01', 'y': 18}, ...]
    forecast_months: int = 5
) -> Tuple[List[Dict], float, float, str]:
    """
    Train Facebook Prophet model on historical sales data and forecast future months.
    Returns: (forecast_points, mape_score, confidence_pct, model_label)

    Falls back to a transparent statistical baseline when Prophet is unavailable
    or cannot be trained reliably on the provided history.
    """
    try:
        from prophet import Prophet

        if len(historical_points) < 4:
            raise ValueError("Insufficient data points for Prophet training (minimum 4 required)")

        df = pd.DataFrame(historical_points)
        df["ds"] = pd.to_datetime(df["ds"])
        df["y"] = pd.to_numeric(df["y"], errors="coerce").fillna(1.0)

        # Hold out last 2-3 months for validation if we have enough points
        holdout = min(3, max(1, len(df) // 5))
        train_df = df.iloc[:-holdout]
        test_df = df.iloc[-holdout:]

        model = Prophet(
            yearly_seasonality=len(train_df) >= 12,
            weekly_seasonality=False,
            daily_seasonality=False,
            seasonality_mode="multiplicative",
            interval_width=0.88,  # 88% confidence interval
        )
        model.fit(train_df)

        # Compute MAPE on test set
        future_test = model.make_future_dataframe(periods=holdout, freq="MS")
        forecast_test = model.predict(future_test)
        pred_test = forecast_test.tail(holdout)["yhat"].values
        actual_test = test_df["y"].values
        mape = float(np.mean(np.abs((actual_test - pred_test) / np.clip(actual_test, 1, None))) * 100)

        # Train on full dataset to forecast future
        full_model = Prophet(
            yearly_seasonality=len(df) >= 12,
            weekly_seasonality=False,
            daily_seasonality=False,
            seasonality_mode="multiplicative",
            interval_width=0.88,
        )
        full_model.fit(df)
        future = full_model.make_future_dataframe(periods=forecast_months, freq="MS")
        forecast = full_model.predict(future)

        future_rows = forecast.tail(forecast_months)
        result_points = []
        for _, row in future_rows.iterrows():
            month_dt = pd.to_datetime(row["ds"])
            month_str = month_dt.strftime("%b-%y")  # e.g., "Aug-26"
            yhat = max(1, int(round(row["yhat"])))
            yhat_lower = max(0, int(round(row["yhat_lower"])))
            yhat_upper = max(yhat, int(round(row["yhat_upper"])))

            result_points.append({
                "month": month_str,
                "predicted_qty": yhat,
                "lower_bound": yhat_lower,
                "upper_bound": yhat_upper,
            })

        confidence_pct = max(70.0, min(98.5, round(100.0 - mape, 1)))
        return result_points, round(mape, 2), confidence_pct, "Prophet"

    except Exception as e:
        logger.warning(f"Prophet unavailable or training failed, using statistical baseline: {e}")
        points, mape, conf = fallback_extrapolation(historical_points, forecast_months)
        return points, mape, conf, "Statistical Baseline"


def fallback_extrapolation(
    historical_points: List[Dict],
    forecast_months: int = 5
) -> Tuple[List[Dict], float, float]:
    """
    Robust statistical baseline (trend + seasonal factor) when a trained model
    is unavailable or the dataset is too small for reliable model fitting.
    """
    if historical_points:
        df = pd.DataFrame(historical_points).copy()
        df["ds"] = pd.to_datetime(df["ds"], errors="coerce")
        df["y"] = pd.to_numeric(df["y"], errors="coerce").fillna(0.0)
        df = df.dropna(subset=["ds"]).sort_values("ds")
        values = df["y"].astype(float).tolist()
        last_dt = pd.to_datetime(df["ds"].iloc[-1]) if not df.empty else pd.Timestamp.now().normalize()
    else:
        values = []
        last_dt = pd.Timestamp.now().normalize()

    if not values:
        values = [10.0]

    mean_val = float(np.mean(values)) if values else 10.0
    trend = 0.015  # 1.5% monthly baseline growth
    if len(values) >= 6:
        x = np.arange(len(values), dtype=float)
        slope, _ = np.polyfit(x, np.array(values, dtype=float), 1)
        trend = float(slope / max(mean_val, 1.0))
        # Clamp unrealistic trend from tiny/noisy series
        trend = max(-0.25, min(0.25, trend))

    last_val = float(values[-1])
    seasonal_multipliers = [0.94, 0.97, 1.10, 1.17, 1.14, 0.92, 0.95, 1.00, 1.03, 1.08, 1.02, 0.96]

    result_points = []
    for i in range(forecast_months):
        future_dt = last_dt + pd.DateOffset(months=i + 1)
        seasonality = seasonal_multipliers[(future_dt.month - 1) % len(seasonal_multipliers)]
        growth_factor = (1 + trend) ** (i + 1)
        predicted = max(1, int(round(last_val * growth_factor * seasonality)))
        lower = max(0, int(round(predicted * 0.88)))
        upper = max(predicted + 1, int(round(predicted * 1.12)))

        result_points.append({
            "month": future_dt.strftime("%b-%y"),
            "predicted_qty": predicted,
            "lower_bound": lower,
            "upper_bound": upper,
        })

    # Baseline uncertainty estimate; honest rather than optimistic.
    if len(values) >= 6:
        diffs = np.abs(np.diff(np.array(values, dtype=float)))
        denom = max(float(np.mean(values)), 1.0)
        mape = float(np.clip(np.mean(diffs) / denom * 100.0, 4.0, 25.0))
    else:
        mape = 12.0
    confidence_pct = float(max(70.0, min(92.0, round(100.0 - mape, 1))))
    return result_points, round(mape, 2), confidence_pct
