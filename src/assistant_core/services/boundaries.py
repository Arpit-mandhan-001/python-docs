from pathlib import Path

from assistant_core.services.errors import BoundaryNotFoundError
from assistant_core.storage import save_text


class WorkspaceBoundary:
    """Confines all file operations strictly to user-approved workspace folders."""

    def __init__(self, allowed_roots: list[Path]) -> None:
        self.allowed_roots = [Path(r).resolve() for r in allowed_roots]

    def resolve_path(self, raw_path: str | Path) -> Path:
        candidate = Path(raw_path)
        for root in self.allowed_roots:
            resolved = (candidate if candidate.is_absolute() else root / candidate).resolve()
            if resolved == root or root in resolved.parents:
                return resolved
        # Return 404-style error so callers cannot probe disallowed sibling folders
        raise BoundaryNotFoundError(f"Path not found: {raw_path}")

    def list_files(self, rel_dir: str = "") -> list[str]:
        results: list[str] = []
        for root in self.allowed_roots:
            target = (root / rel_dir).resolve() if rel_dir else root
            if target != root and root not in target.parents:
                raise BoundaryNotFoundError(f"Path not found: {rel_dir}")
            if not target.exists() or not target.is_dir():
                continue
            for item in sorted(target.rglob("*")):
                if item.is_file():
                    results.append(str(item.relative_to(root)).replace("\\", "/"))
        return results

    def read_file(self, rel_path: str) -> str:
        resolved = self.resolve_path(rel_path)
        if not resolved.exists() or not resolved.is_file():
            raise BoundaryNotFoundError(f"File not found: {rel_path}")
        return resolved.read_text(encoding="utf-8")

    def write_file(self, rel_path: str, content: str) -> Path:
        resolved = self.resolve_path(rel_path)
        save_text(resolved, content)
        return resolved
