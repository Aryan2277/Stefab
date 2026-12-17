import time
import traceback
import uuid
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from loguru import logger
from app.database import SessionLocal
from app.models.audit import ErrorLog
from app.utils.request_context import request_id_var


class StructuredLoggingMiddleware(BaseHTTPMiddleware):
    """
    Middleware that performs structured logging for every API request
    and persists 5xx server exceptions to the database error_logs table.
    """
    async def dispatch(self, request: Request, call_next) -> Response:
        start_time = time.time()
        client_ip = request.client.host if request.client else "unknown"
        method = request.method
        url_path = request.url.path

        incoming = request.headers.get("X-Request-ID")
        request_id = incoming if incoming and len(incoming) <= 64 else uuid.uuid4().hex
        token = request_id_var.set(request_id)

        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            duration_ms = round((time.time() - start_time) * 1000, 2)
            status_code = response.status_code

            log_msg = f"{method} {url_path} - Status: {status_code} - {duration_ms}ms - IP: {client_ip}"
            if status_code >= 500:
                logger.error(log_msg)
            elif status_code >= 400:
                logger.warning(log_msg)
            else:
                logger.info(log_msg)

            return response
        except Exception as exc:
            duration_ms = round((time.time() - start_time) * 1000, 2)
            stack_trace = traceback.format_exc()
            logger.exception(f"Unhandled Exception on {method} {url_path} from {client_ip}: {str(exc)}")

            # Persist error directly to error_logs table
            try:
                db = SessionLocal()
                err_record = ErrorLog(
                    level="CRITICAL",
                    message=f"{type(exc).__name__}: {str(exc)}",
                    stack_trace=stack_trace,
                    endpoint=f"{method} {url_path}",
                    client_ip=client_ip
                )
                db.add(err_record)
                db.commit()
                db.close()
            except Exception as db_err:
                logger.error(f"Failed to record exception to database error_logs: {db_err}")

            raise exc
        finally:
            request_id_var.reset(token)
