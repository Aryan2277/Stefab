"""Security headers and request-body size limits (Stage 4)."""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.config import settings

# Endpoints that legitimately carry large bodies (CSV/XLSX imports).
_LARGE_BODY_PREFIXES = ("/upload",)

# Swagger/ReDoc load their assets from a CDN, so the API's strict CSP is not
# applied there. JSON API responses never need to load anything.
_DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")

_API_CSP = (
    "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
    "form-action 'none'; object-src 'none'"
)
_DOCS_CSP = (
    "default-src 'self' https://cdn.jsdelivr.net; style-src 'self' "
    "'unsafe-inline' https://cdn.jsdelivr.net; script-src 'self' "
    "https://cdn.jsdelivr.net; img-src 'self' data: https://fastapi.tiangolo.com; "
    "frame-ancestors 'none'; object-src 'none'"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        if not settings.SECURITY_HEADERS_ENABLED:
            return response

        headers = response.headers
        headers.setdefault("X-Content-Type-Options", "nosniff")
        headers.setdefault("X-Frame-Options", "DENY")
        headers.setdefault("Referrer-Policy", "no-referrer")
        headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        headers.setdefault("Cross-Origin-Resource-Policy", "same-site")
        path = request.url.path
        headers.setdefault(
            "Content-Security-Policy",
            _DOCS_CSP if path in _DOCS_PATHS or path.startswith("/docs") else _API_CSP,
        )

        # Only meaningful (and only safe) over TLS; a plain-HTTP app must not pin
        # HSTS on the origin.
        is_https = (
            request.url.scheme == "https"
            or request.headers.get("x-forwarded-proto", "").lower() == "https"
        )
        if is_https and settings.SECURITY_HSTS_SECONDS > 0:
            headers.setdefault(
                "Strict-Transport-Security",
                f"max-age={settings.SECURITY_HSTS_SECONDS}; includeSubDomains",
            )
        return response


class RequestBodyLimitMiddleware(BaseHTTPMiddleware):
    """Reject oversized requests early using Content-Length.

    Import endpoints keep their own, larger limit and are excluded here.
    """

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if request.method in ("POST", "PUT", "PATCH") and not path.startswith(
            _LARGE_BODY_PREFIXES
        ):
            raw_length = request.headers.get("content-length")
            if raw_length is not None:
                try:
                    length = int(raw_length)
                except ValueError:
                    return JSONResponse(
                        {"detail": "Invalid Content-Length header."}, status_code=400
                    )
                limit = settings.MAX_REQUEST_BODY_MB * 1024 * 1024
                if length > limit:
                    return JSONResponse(
                        {"detail": f"Request body exceeds {settings.MAX_REQUEST_BODY_MB} MB."},
                        status_code=413,
                    )
        return await call_next(request)
