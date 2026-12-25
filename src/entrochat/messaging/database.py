from contextlib import contextmanager
import os
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .models import Base


DEFAULT_DATABASE_URL = "sqlite:///./data/entrochat_chat.db"


class Database:
    def __init__(self, url: str | None = None) -> None:
        self.url = url or os.getenv("ENTROCHAT_CHAT_DATABASE_URL", DEFAULT_DATABASE_URL)
        parsed_url = make_url(self.url)
        connect_args: dict = {}
        engine_options: dict = {}
        if parsed_url.get_backend_name() == "sqlite":
            connect_args["check_same_thread"] = False
            if parsed_url.database in (None, "", ":memory:"):
                engine_options["poolclass"] = StaticPool
            else:
                Path(parsed_url.database).expanduser().resolve().parent.mkdir(
                    parents=True,
                    exist_ok=True,
                )

        self.engine = create_engine(
            self.url,
            connect_args=connect_args,
            **engine_options,
        )
        self.session_factory = sessionmaker(
            bind=self.engine,
            class_=Session,
            autoflush=False,
            expire_on_commit=False,
        )
        if parsed_url.get_backend_name() == "sqlite":
            event.listen(self.engine, "connect", self._enable_sqlite_foreign_keys)

    @staticmethod
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    def create_schema(self) -> None:
        Base.metadata.create_all(self.engine)

    @contextmanager
    def session(self) -> Iterator[Session]:
        db_session = self.session_factory()
        try:
            yield db_session
        except Exception:
            db_session.rollback()
            raise
        finally:
            db_session.close()

    def dispose(self) -> None:
        self.engine.dispose()
