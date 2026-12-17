from typing import Optional
from datetime import datetime
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    api_version: str
    database_connected: bool
    redis_connected: bool
    timestamp: datetime


class SystemStatusResponse(BaseModel):
    api_status: str
    database_status: str
    redis_status: str
    app_version: str = "2.0.0"
    uptime_seconds: Optional[int] = None
    db_size_bytes: Optional[int] = None
    db_size_display: Optional[str] = None
    last_backup_time: Optional[datetime] = None
    last_backup_status: Optional[str] = None
    last_data_sync_time: Optional[datetime] = None
    last_model_training_time: Optional[datetime] = None
    current_model_mape: float
    current_model_accuracy_pct: float
    error_count_last_24h: int
    api_error_count_last_24h: Optional[int] = None
    failed_forecast_count: int = 0
    active_users_last_15m: int = 0
    active_users_last_1h: int
    total_orders_in_db: int
    total_machines_configured: int


class ErrorLogResponse(BaseModel):
    id: int
    level: str
    message: str
    stack_trace: Optional[str] = None
    endpoint: Optional[str] = None
    client_ip: Optional[str] = None
    timestamp: datetime

    class Config:
        from_attributes = True
