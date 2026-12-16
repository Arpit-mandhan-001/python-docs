import argparse
import shutil
from pathlib import Path

from assistant_core.api.app import create_app
from assistant_core.config import load_settings
from assistant_core.db import DataStore, seed_database
from assistant_core.logger import get_logger
from assistant_core.observability import get_observer
from assistant_core.seed_profile import seed_from_sample

ROOT_DIR = Path(__file__).resolve().parents[2]


def _seed_workspace_files(seed_dir: Path, data_dir: Path) -> None:
    # Seed M3 sample files folder idempotently if not already present
    src_files = seed_dir / "files"
    dest_files = data_dir / "files"
    if src_files.exists() and not dest_files.exists():
        shutil.copytree(src_files, dest_files)


def bootstrap() -> tuple:
    settings = load_settings()
    logger = get_logger(
        "main",
        log_dir=settings.data_dir / "logs",
        level=settings.log_level,
        secrets=[settings.api_key, settings.api_token],
    )
    observer = get_observer(data_dir=settings.data_dir)
    seed_dir = ROOT_DIR / "seed_data"

    with observer.track("app_bootstrap", details={"data_dir": str(settings.data_dir)}):
        if seed_dir.exists():
            seed_from_sample(sample_dir=seed_dir, data_dir=settings.data_dir)
            _seed_workspace_files(seed_dir=seed_dir, data_dir=settings.data_dir)

        store = DataStore(data_dir=settings.data_dir)
        if seed_dir.exists():
            counts = seed_database(seed_dir=seed_dir, store=store)
            logger.info(
                "Database ready at %s (seeded=%s, skipped=%s)",
                store.db_path,
                counts["seeded"],
                counts["skipped"],
            )

    return settings, store, logger


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the Personal Backend Assistant.")
    parser.add_argument("--setup-only", action="store_true", help="Run setup and seeding without starting the HTTP server.")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface to bind (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind (default: 8000).")
    args = parser.parse_args()

    settings, store, logger = bootstrap()
    if args.setup_only:
        logger.info("Setup complete (--setup-only).")
        store.close()
        return

    import uvicorn

    app = create_app(settings=settings, store=store)
    logger.info("Starting local API server at http://%s:%s (docs at /docs)", args.host, args.port)
    try:
        uvicorn.run(app, host=args.host, port=args.port)
    finally:
        store.close()


if __name__ == "__main__":
    main()
