from typing import List, Dict, Tuple
import pandas as pd
import numpy as np
from loguru import logger


def train_and_forecast_rf(
    historical_points: List[Dict],
    forecast_months: int = 5
) -> Tuple[List[Dict], float, float, str]:
    """
    Train Random Forest Regressor on time-series lag features.
    Returns: (forecast_points, mape_score, confidence_pct, model_label)
    """
    try:
        from sklearn.ensemble import RandomForestRegressor

        if len(historical_points) < 6:
            raise ValueError("Insufficient data points for Random Forest (minimum 6 required)")

        df = pd.DataFrame(historical_points)
        df["ds"] = pd.to_datetime(df["ds"])
        df["y"] = pd.to_numeric(df["y"], errors="coerce").fillna(1.0)
        df["month"] = df["ds"].dt.month
        df["year"] = df["ds"].dt.year

        # Create lag features
        df["lag_1"] = df["y"].shift(1)
        df["lag_2"] = df["y"].shift(2)
        df["lag_3"] = df["y"].shift(3)
        df = df.dropna().reset_index(drop=True)

        if len(df) < 3:
            raise ValueError("Not enough rows after lag creation")

        feature_cols = ["month", "year", "lag_1", "lag_2", "lag_3"]
        X = df[feature_cols]
        y = df["y"]

        # Holdout validation
        train_len = max(len(X) - 2, 2)
        X_train, y_train = X.iloc[:train_len], y.iloc[:train_len]
        X_test, y_test = X.iloc[train_len:], y.iloc[train_len:]

        rf = RandomForestRegressor(n_estimators=100, random_state=42, max_depth=5)
        rf.fit(X_train, y_train)

        pred_test = rf.predict(X_test)
        mape = float(np.mean(np.abs((y_test.values - pred_test) / np.clip(y_test.values, 1, None))) * 100)

        # Full fit
        rf.fit(X, y)

        # Iterative multi-step forecasting
        last_row = df.iloc[-1]
        cur_lag1 = float(last_row["y"])
        cur_lag2 = float(last_row["lag_1"])
        cur_lag3 = float(last_row["lag_2"])
        last_dt = pd.to_datetime(last_row["ds"])

        result_points = []
        for i in range(forecast_months):
            future_dt = last_dt + pd.DateOffset(months=i + 1)
            future_features = pd.DataFrame([{
                "month": future_dt.month,
                "year": future_dt.year,
                "lag_1": cur_lag1,
                "lag_2": cur_lag2,
                "lag_3": cur_lag3,
            }])

            pred_qty = max(1, int(round(rf.predict(future_features)[0])))
            lower = max(0, int(round(pred_qty * 0.85)))
            upper = max(pred_qty + 1, int(round(pred_qty * 1.15)))

            result_points.append({
                "month": future_dt.strftime("%b-%y"),
                "predicted_qty": pred_qty,
                "lower_bound": lower,
                "upper_bound": upper,
            })

            cur_lag3 = cur_lag2
            cur_lag2 = cur_lag1
            cur_lag1 = pred_qty

        confidence_pct = max(65.0, min(97.0, round(100.0 - mape, 1)))
        return result_points, round(mape, 2), confidence_pct, "Random Forest Regressor"

    except Exception as e:
        logger.warning(f"Random Forest training fallback: {e}")
        from app.ml.prophet_model import fallback_extrapolation
        points, mape, conf = fallback_extrapolation(historical_points, forecast_months)
        return points, mape, conf, "Statistical Baseline"
