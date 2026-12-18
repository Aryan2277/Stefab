import os
from contextlib import nullcontext
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.ml import chronos_model
from app.services import forecast_service as service


@pytest.mark.parametrize("count", [0, 3])
def test_limited_history(monkeypatch, count):
    monkeypatch.setattr(chronos_model, "_pipeline", lambda _: pytest.fail("unexpected load"))
    history = [{"ds": f"2025-0{i+1}-01", "y": 5} for i in range(count)]
    primary, outputs, failed = service._compute_forecast_points(history, 5)
    assert not outputs
    assert len(primary.points) == 5
    assert primary.model_used == "Statistical Baseline (Limited History)"


def test_load_failure(monkeypatch):
    def unavailable(model_id):
        raise OSError("offline")

    if service.settings.CHRONOS_RUNTIME == "onnx":
        from app.ml import chronos_onnx
        monkeypatch.setattr(chronos_onnx, "session", unavailable)
    else:
        monkeypatch.setattr(chronos_model, "_pipeline", unavailable)
    history = [{"ds": f"2025-0{i+1}-01", "y": 5} for i in range(6)]
    primary, outputs, failed = service._compute_forecast_points(history, 5)
    assert not outputs
    assert primary.model_used == "Statistical Baseline"
    assert len(primary.points) == 5


def test_model_switch_and_response(monkeypatch):
    engine = create_engine("sqlite://")
    service.ForecastResult.__table__.create(engine)
    cache = {}
    calls = []
    history = [{"ds": f"2025-{i:02}-01", "y": i} for i in range(1, 13)]

    def fake(history, horizon, model_id, skip):
        calls.append(model_id)
        return [dict(month="Jan-26", predicted_qty=2, lower_bound=1, upper_bound=3)] * horizon, 12, 88, model_id

    monkeypatch.setattr(service, "forecast_chronos", fake)
    monkeypatch.setattr(service, "get_monthly_orders_for_machine", lambda *_: history)
    monkeypatch.setattr(service, "get_data_version", lambda _: 1)
    monkeypatch.setattr(service, "advisory_lock", lambda *_: nullcontext(True))
    monkeypatch.setattr(service, "get_cache", cache.get)
    monkeypatch.setattr(service, "set_cache", cache.__setitem__)
    with Session(engine) as db:
        wrapper = MagicMock(wraps=db)
        def query(model):
            if model is service.Machine:
                q = MagicMock()
                q.filter.return_value.first.return_value = service.Machine(id=1, model_code="A", name="Demo")
                return q
            return db.query(model)
        wrapper.query.side_effect = query
        for preferred in chronos_model.MODEL_IDS:
            monkeypatch.setattr(service.settings, "CHRONOS_MODEL_ID", preferred)
            result = service.run_forecast_for_machine(1, wrapper)
            assert result.model_used == preferred
            assert len(result.model_forecasts) == 2
            assert service.run_forecast_for_machine(1, wrapper) == result
            assert db.query(service.ForecastResult).count() == 5
            assert service.ForecastResponse.model_validate_json(result.model_dump_json()) == result
        assert calls == list(chronos_model.MODEL_IDS) * 2


def test_one_failure_and_partial_month(monkeypatch):
    now = service.date.today().replace(day=1)
    history = [{"ds": d.date().isoformat(), "y": 6} for d in service.pd.date_range(end=now, periods=8, freq="MS")]
    def fake(completed, horizon, model_id, skip):
        assert completed == history[:-1] and skip == 1
        if model_id == chronos_model.MODEL_IDS[0]:
            raise OSError
        return [dict(month="Jan-26", predicted_qty=2, lower_bound=1, upper_bound=3)] * horizon, 12, 88, model_id
    monkeypatch.setattr(service, "forecast_chronos", fake)
    primary, outputs, failed = service._compute_forecast_points(history, 5)
    assert failed == [chronos_model.MODEL_IDS[0]]
    assert primary == outputs[0] and primary.model_used == chronos_model.MODEL_IDS[1]


@pytest.mark.skipif(os.getenv("RUN_CHRONOS") != "1", reason="requires local model weights")
def test_paired_cpu_inference():
    history = [{"ds": f"2025-{i:02}-01", "y": 10 + i} for i in range(1, 13)]
    primary, outputs, failed = service._compute_forecast_points(history, 5)
    assert not failed and len(outputs) == 2
    assert primary.model_used == service.settings.CHRONOS_MODEL_ID
    for result in outputs:
        assert result.mape_score >= 0 and 0 <= result.confidence_pct <= 100
        assert [p.month for p in result.points] == ["Jan-26", "Feb-26", "Mar-26", "Apr-26", "May-26"]
        assert all(0 <= p.lower_bound <= p.predicted_qty <= p.upper_bound for p in result.points)
        if service.settings.CHRONOS_RUNTIME == "onnx":
            from app.ml.chronos_onnx import session
            name = "bolt" if result.model_used == chronos_model.MODEL_IDS[0] else "chronos2"
            assert session(name) is session(name)
        else:
            assert chronos_model._pipeline(result.model_used) is chronos_model._pipeline(result.model_used)
