from pathlib import Path

from assistant_core.config import load_settings
from assistant_core.logger import get_logger
from assistant_core.observability import get_observer
from assistant_core.storage import load_json, load_text, save_json, save_text

SEED_FILES = (
    "sample/text-snippets-mixed.txt",
    "profile/settings-utterances.txt",
    "profile/personas.json",
    "profile/profile.json",
    "profile/settings-profiles.json",
    "profile/vocabulary.json",
)


def seed_from_sample(sample_dir: Path, data_dir: Path, overwrite: bool = False) -> list[Path]:
    logger = get_logger("seed_profile", log_dir=data_dir / "logs")
    observer = get_observer(data_dir=data_dir)
    seeded: list[Path] = []

    with observer.track("seed_profile", details={"sample_dir": str(sample_dir), "overwrite": overwrite}):
        for rel_path in SEED_FILES:
            src = sample_dir / rel_path
            if not src.exists():
                raise FileNotFoundError(f"Missing seed file: {src}")
            dest = data_dir / rel_path
            # Skip existing files so running seed twice never duplicates or wipes edits
            if dest.exists() and not overwrite:
                logger.info("Skipped %s (already exists at %s)", rel_path, dest)
                continue
            if src.suffix == ".json":
                save_json(dest, load_json(src))
            else:
                save_text(dest, load_text(src))
            seeded.append(dest)
            logger.info("Seeded %s into %s", rel_path, dest)

    return seeded


def main() -> None:
    settings = load_settings()
    seed_dir = Path(__file__).resolve().parents[2] / "seed_data"
    seed_from_sample(sample_dir=seed_dir, data_dir=settings.data_dir)


if __name__ == "__main__":
    main()
