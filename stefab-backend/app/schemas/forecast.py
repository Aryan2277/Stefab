from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class ForecastPoint(BaseModel):
    month: str  # e.g., "Aug-26" or "2026-08"
    predicted_qty: int
    lower_bound: int
    upper_bound: int


class ModelForecast(BaseModel):
    model_used: str
    mape_score: float
    confidence_pct: float
    points: List[ForecastPoint]


class ForecastResponse(BaseModel):
    model_forecasts: List[ModelForecast] = Field(default_factory=list)
    unavailable_models: List[str] = Field(default_factory=list)
    machine_id: int
    machine_code: str
    machine_name: str
    model_used: str
    mape_score: float
    confidence_pct: float
    generated_at: datetime
    points: List[ForecastPoint]
    historical_last_12: List[dict]  # month, quantity


class ForecastSummaryItem(BaseModel):
    """
    Latest persisted forecast per machine, aggregated for summary tables/charts.
    Read straight from the forecast_results table (no model re-training).
    """

    machine_id: int
    model_code: str
    machine_name: str
    category: Optional[str] = None
    unit_price: float
    color: str
    months: List[ForecastPoint]
    forecast_total: int
    mape_score: Optional[float] = None
    confidence_pct: float
    model_used: Optional[str] = None
    last_actual_monthly_avg: Optional[float] = None
    trend_pct: Optional[float] = None
    generated_at: Optional[datetime] = None
    data_version: Optional[int] = None
    is_stale: bool = False


class ModelComparisonItem(BaseModel):
    model_name: str
    model_type: str
    # Only metrics persisted by the forecast runs are reported. RMSE/R2/training
    # time are not stored, so they stay None instead of being invented.
    mape: float
    rmse: Optional[float] = None
    r2_score: Optional[float] = None
    training_time_sec: Optional[float] = None
    confidence_score: float
    status: str  # Selected, Runner-up, Available
    strengths: str
    selected_for: str


class ForecastRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: str
    status: str
    trigger_source: str
    data_version: Optional[int] = None
    config_hash: Optional[str] = None
    machines_total: int
    machines_completed: int
    machines_failed: int
    error_details: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    deduplicated: bool = False


class ForecastStatusResponse(BaseModel):
    data_version: int
    latest_run: Optional[ForecastRunResponse] = None
    machines_total: int
    machines_with_current_forecast: int
    stale: bool


class RetrainResponse(BaseModel):
    task_id: str
    status: str
    message: str
    models_evaluated: int
