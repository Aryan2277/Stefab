from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class ImportResult(BaseModel):
    import_id: int
    filename: str
    import_type: str
    status: str
    rows_imported: int
    rows_rejected: int
    errors: List[str]
    message: str
    data_version: Optional[int] = None
    forecast_run_id: Optional[int] = None
    forecast_status: Optional[str] = None


class ImportHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    import_type: str
    status: str
    rows_imported: int
    rows_rejected: int
    error_details: Optional[str] = None
    imported_at: datetime
    user_email: Optional[str] = None
    user_full_name: Optional[str] = None
    branch_id: Optional[int] = None
    branch_name: Optional[str] = None
    branch_code: Optional[str] = None
