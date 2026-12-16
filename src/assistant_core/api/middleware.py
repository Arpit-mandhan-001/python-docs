import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from assistant_core.config import Settings
from assistant_core.db.history import ConflictError, NotFoundError
from assistant_core.observability import get_observer
from assistant_core.services.errors import BoundaryNotFoundError, ValidationError


class InMemoryRateLimiter:
    """Sliding-window per-token rate limiter."""

    def __init__(self, max_per_minute: int) -> None:
        self.max_per_minute = max_per_minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> bool:
        now = time.monotonic()
        window = self._hits[key]
        while window and now - window[0] > 60.0:
            window.popleft()
        if len(window) >= self.max_per_minute:
            return False
        window.append(now)
        return True


def enforce_rate_limit(request: Request) -> None:
    limiter: InMemoryRateLimiter = request.app.state.rate_limiter
    client_key = request.client.host if request.client else "local"
    if not limiter.check(client_key):
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Try again shortly.")


async def request_guard_and_observability(request: Request, call_next):
    settings: Settings = request.app.state.settings
    observer = get_observer(data_dir=settings.data_dir)

    # Enforce maximum request body size (5 MB default) before routing
    body = await request.body()
    if len(body) > settings.max_request_bytes:
        return JSONResponse(
            status_code=413,
            content={"error": "payload_too_large", "detail": "Request exceeds maximum allowed size.", "run_id": observer.run_id},
        )

    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000

    response.headers["X-API-Version"] = "1"
    response.headers["X-Run-Id"] = observer.run_id

    status_label = "ok" if response.status_code < 400 else "error"
    observer.record(
        action="http_request",
        status=status_label,
        duration_ms=elapsed_ms,
        details={"method": request.method, "path": request.url.path, "status_code": response.status_code},
    )
    return response


def register_exception_handlers(app) -> None:
    @app.exception_handler(BoundaryNotFoundError)
    async def _boundary_not_found(_request: Request, exc: BoundaryNotFoundError):
        return JSONResponse(status_code=404, content={"error": "not_found", "detail": str(exc)})

    @app.exception_handler(NotFoundError)
    async def _not_found(_request: Request, exc: NotFoundError):
        return JSONResponse(status_code=404, content={"error": "not_found", "detail": str(exc)})

    @app.exception_handler(ConflictError)
    async def _conflict(_request: Request, exc: ConflictError):
        return JSONResponse(status_code=409, content={"error": "conflict", "detail": str(exc)})

    @app.exception_handler(ValidationError)
    async def _validation(_request: Request, exc: ValidationError):
        return JSONResponse(status_code=422, content={"error": "validation_error", "detail": str(exc)})

    @app.exception_handler(Exception)
    async def _unhandled(_request: Request, _exc: Exception):
        # Never expose internal stack traces or secrets to HTTP callers
        return JSONResponse(status_code=500, content={"error": "internal_error", "detail": "Unexpected server error."})
