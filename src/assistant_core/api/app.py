from fastapi import FastAPI

from assistant_core.api.middleware import (
    InMemoryRateLimiter,
    register_exception_handlers,
    request_guard_and_observability,
)
from assistant_core.api.v1_routes import router as v1_router
from assistant_core.config import Settings, load_settings
from assistant_core.db.store import DataStore
from assistant_core.services.assistant_service import AssistantService
from assistant_core.services.boundaries import WorkspaceBoundary
from assistant_core.services.hooks import HookManager


def create_app(
    settings: Settings | None = None,
    store: DataStore | None = None,
    boundary: WorkspaceBoundary | None = None,
    hooks: HookManager | None = None,
) -> FastAPI:
    cfg = settings or load_settings()
    db_store = store or DataStore(data_dir=cfg.data_dir)
    allowed = cfg.allowed_workspaces or [cfg.data_dir / "files" / "workspace"]
    ws_boundary = boundary or WorkspaceBoundary(allowed_roots=allowed)
    hook_mgr = hooks or HookManager(data_dir=cfg.data_dir)
    service = AssistantService(store=db_store, boundary=ws_boundary, hooks=hook_mgr)

    app = FastAPI(
        title="Personal Backend Assistant Local API",
        version="1.0.0",
        description="Local-first service layer and HTTP API (v1).",
    )
    app.state.settings = cfg
    app.state.store = db_store
    app.state.service = service
    app.state.rate_limiter = InMemoryRateLimiter(max_per_minute=cfg.rate_limit_per_min)

    app.middleware("http")(request_guard_and_observability)
    register_exception_handlers(app)
    app.include_router(v1_router)
    return app


def run_server() -> None:
    import uvicorn

    cfg = load_settings()
    app = create_app(settings=cfg)
    # Bind strictly to loopback so nobody on shared Wi-Fi can reach the assistant
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    run_server()
