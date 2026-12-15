from pathlib import Path

import pytest

from assistant_core.db.connection import connect_db, get_db_path, transaction
from assistant_core.db.migrations import downgrade, get_current_version, upgrade
from assistant_core.observability import reset_observer


def test_db_uses_wal_foreign_keys_and_rolls_back_on_error(tmp_path: Path) -> None:
    db_path = get_db_path(tmp_path)
    conn = connect_db(db_path)
    upgrade(conn, target_version=1)

    mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
    assert mode.lower() == "wal"
    assert fk == 1

    with pytest.raises(RuntimeError, match="abort"):
        with transaction(conn):
            conn.execute(
                "INSERT INTO projects (id, name, created_at, updated_at) VALUES ('p1', 'Temp', '2026-01-01', '2026-01-01');"
            )
            raise RuntimeError("abort")

    row = conn.execute("SELECT * FROM projects WHERE id = 'p1';").fetchone()
    assert row is None
    conn.close()


def test_migrations_upgrade_backfill_and_downgrade_keep_data(tmp_path: Path) -> None:
    reset_observer(data_dir=tmp_path, run_id="mig-test")
    conn = connect_db(get_db_path(tmp_path))

    assert upgrade(conn, target_version=1) == [1]
    assert get_current_version(conn) == 1

    # Insert a note at v1 before upgrading to v2
    conn.execute(
        """
        INSERT INTO notes (id, title, body, created_at, updated_at)
        VALUES ('n1', 'Day One', 'four words in here', '2026-01-01', '2026-01-01');
        """
    )
    conn.commit()

    assert upgrade(conn) == [2, 3]
    assert get_current_version(conn) == 3
    row = conn.execute("SELECT body, word_count FROM notes WHERE id = 'n1';").fetchone()
    assert row["body"] == "four words in here"
    assert row["word_count"] == 4

    # Downgrade to v1 and verify the note data still survives
    assert downgrade(conn, target_version=1) == [3, 2]
    assert get_current_version(conn) == 1
    row_v1 = conn.execute("SELECT title, body FROM notes WHERE id = 'n1';").fetchone()
    assert row_v1["title"] == "Day One"
    conn.close()
