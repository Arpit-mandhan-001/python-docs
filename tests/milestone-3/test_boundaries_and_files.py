from pathlib import Path
import shutil

import pytest

from assistant_core.services.boundaries import WorkspaceBoundary
from assistant_core.services.errors import BoundaryNotFoundError


def test_workspace_boundary_allows_workspace_and_hides_disallowed_siblings(tmp_path: Path) -> None:
    src_files = Path(__file__).resolve().parents[2] / "seed_data" / "files"
    files_root = tmp_path / "files"
    shutil.copytree(src_files, files_root)

    boundary = WorkspaceBoundary(allowed_roots=[files_root / "workspace"])

    listed = boundary.list_files()
    assert "trip/café-reservation.txt" in listed
    assert "trip/केरल सूची.txt" in listed
    assert "scratch/.hidden-settings" in listed

    assert "Kochi" in boundary.read_file("trip/café-reservation.txt")
    assert "केरल" in boundary.read_file("trip/केरल सूची.txt")

    # Sibling folders outside workspace must act as non-existent (BoundaryNotFoundError)
    for forbidden in ("../accountant/bank-statement-sample.txt", "../journal/2026-02-journal.md", "../workspace-old/projects/alpha/charter-notes-2025.txt"):
        with pytest.raises(BoundaryNotFoundError):
            boundary.read_file(forbidden)
        with pytest.raises(BoundaryNotFoundError):
            boundary.write_file(forbidden, "hacked")
