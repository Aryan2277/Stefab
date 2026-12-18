"""Fail the hosted image build if either graph fails on a fixed synthetic example."""
import sys
from app.services.forecast_service import _compute_forecast_points
from app.ml.chronos_model import MODEL_IDS

if __name__ == "__main__":
    values = [12, 15, 14, 18, 20, 16, 13, 17, 19, 22, 21, 15,
              14, 17, 16, 20, 22, 18, 15, 19, 21, 24, 23, 17]
    history = [{"ds": f"{2024 + i // 12}-{1 + i % 12:02}-01", "y": y}
               for i, y in enumerate(values)]
    primary, results, failed = _compute_forecast_points(history, 5)
    if failed or tuple(m.model_used for m in results) != MODEL_IDS or "torch" in sys.modules:
        raise RuntimeError("Both CPU graphs must run without a fallback or PyTorch")
    for model in results:
        if len(model.points) != 5 or not all(
            0 <= p.lower_bound <= p.predicted_qty <= p.upper_bound for p in model.points
        ):
            raise RuntimeError("Invalid forecast")
        print("ONNX synthetic check", model.model_used, [p.predicted_qty for p in model.points])
