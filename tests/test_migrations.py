"""Real Alembic upgrade tests on disposable SQLite files."""

from pathlib import Path
import sqlite3
from uuid import uuid4

from alembic import command
from alembic.config import Config


def config_for(database_path: Path) -> Config:
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")
    return config


def test_upgrade_preserves_existing_rows_and_adds_credentials(tmp_path: Path) -> None:
    database_path = tmp_path / "migration.sqlite"
    config = config_for(database_path)
    command.upgrade(config, "0634d323d43f")

    participant_id = str(uuid4())
    conversation_id = str(uuid4())
    message_id = str(uuid4())
    with sqlite3.connect(database_path) as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute(
            "INSERT INTO participants (id, display_name, created_at) VALUES (?, ?, ?)",
            (participant_id, "Existing User", "2026-01-01T00:00:00Z"),
        )
        connection.execute(
            "INSERT INTO conversations (id, created_at) VALUES (?, ?)",
            (conversation_id, "2026-01-01T00:00:00Z"),
        )
        connection.execute(
            "INSERT INTO conversation_participants (conversation_id, participant_id, joined_at) VALUES (?, ?, ?)",
            (conversation_id, participant_id, "2026-01-01T00:00:00Z"),
        )
        connection.execute(
            """INSERT INTO messages
               (id, conversation_id, sender_id, client_message_id, content, created_at, is_e2ee)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (message_id, conversation_id, participant_id, str(uuid4()), "preserved", "2026-01-01T00:00:00Z", 0),
        )

    command.upgrade(config, "head")

    with sqlite3.connect(database_path) as connection:
        participant_columns = {row[1] for row in connection.execute("PRAGMA table_info(participants)")}
        conversation_columns = {row[1] for row in connection.execute("PRAGMA table_info(conversations)")}
        assert "enrollment_secret_hash" in participant_columns
        assert "join_token_hash" in conversation_columns
        assert connection.execute(
            "SELECT display_name FROM participants WHERE id = ?",
            (participant_id,),
        ).fetchone() == ("Existing User",)
        assert connection.execute(
            "SELECT content FROM messages WHERE id = ?",
            (message_id,),
        ).fetchone() == ("preserved",)
        assert connection.execute(
            "SELECT enrollment_secret_hash FROM participants WHERE id = ?",
            (participant_id,),
        ).fetchone() == (None,)
        assert connection.execute(
            "SELECT join_token_hash FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone() == (None,)


def test_fresh_database_upgrades_to_head(tmp_path: Path) -> None:
    database_path = tmp_path / "fresh.sqlite"
    command.upgrade(config_for(database_path), "head")
    with sqlite3.connect(database_path) as connection:
        tables = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )}
        assert {"participants", "conversations", "devices", "prekeys", "envelopes", "device_tokens"} <= tables
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "9dc5c6ee3682",
        )
