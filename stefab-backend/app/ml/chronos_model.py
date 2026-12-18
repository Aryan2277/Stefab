from functools import lru_cache
from threading import Lock
from pathlib import Path
import os

import numpy as np
import pandas as pd

from app.config import settings

MODEL_IDS = ("amazon/chronos-bolt-tiny", "amazon/chronos-2")
_inference_lock = Lock()


@lru_cache(maxsize=2)
def _pipeline(model_id):
    from chronos import BaseChronosPipeline

    # Prefer the existing offline snapshots installed alongside this environment.
    import sys
    cache = Path(sys.prefix) / "hf" / "hub"
    if cache.is_dir() and not os.getenv("HF_HOME") and not os.getenv("HF_HUB_CACHE"):
        from huggingface_hub import snapshot_download
        from huggingface_hub.errors import LocalEntryNotFoundError
        try:
            local = snapshot_download(model_id, cache_dir=cache, local_files_only=True)
        except LocalEntryNotFoundError:
            pass
        else:
            return BaseChronosPipeline.from_pretrained(local, device_map="cpu", local_files_only=True)

    options = {}
    if settings.HF_TOKEN:
        options["token"] = settings.HF_TOKEN.get_secret_value()
    return BaseChronosPipeline.from_pretrained(model_id, device_map="cpu", **options)


def _predict(pipeline, values, horizon, model_id):
    import torch

    context = torch.tensor(values, dtype=torch.float32).reshape(1, -1)
    if model_id == "amazon/chronos-2":
        context = context.unsqueeze(1)  # batch, variate, time
    with torch.inference_mode():
        quantiles, _ = pipeline.predict_quantiles(
            context,
            prediction_length=horizon,
            quantile_levels=[0.1, 0.5, 0.9],
        )
    # Bolt returns a batch tensor, Chronos-2 a list of per-series tensors.
    result = quantiles[0].float().cpu().numpy().reshape(horizon, 3)
    if not np.isfinite(result).all():
        raise ValueError("Non-finite Chronos predictions")
    return np.maximum(result, 0)


def forecast_chronos(history, forecast_months, model_id, skip_months=0):
    """Validate on completed months and skip any partial month before next month."""
    values = np.asarray([row["y"] for row in history], dtype=float)
    holdout = min(3, max(1, len(values) // 5))
    # Serialize cold starts and inference to limit peak CPU memory.
    with _inference_lock:
        if settings.CHRONOS_RUNTIME == "onnx":
            from app.ml.chronos_onnx import predict

            def run(context, horizon):
                return predict(model_id, context, horizon)
        else:
            pipeline = _pipeline(model_id)

            def run(context, horizon):
                return _predict(pipeline, context, horizon, model_id)

        validation = run(values[:-holdout], holdout)[:, 1]
        future = run(values, forecast_months + skip_months)[skip_months:]

    actual = values[-holdout:]
    mape = float(np.mean(np.abs(actual - validation) / np.maximum(actual, 1)) * 100)
    last = pd.Timestamp(history[-1]["ds"])
    points = []
    for i, row in enumerate(future, 1 + skip_months):
        low, median, high = map(round, map(float, row))
        points.append({
            "month": (last + pd.DateOffset(months=i)).strftime("%b-%y"),
            "predicted_qty": median,
            "lower_bound": min(low, median),
            "upper_bound": max(high, median),
        })
    return points, round(mape, 2), max(0.0, round(100 - mape, 1)), model_id
