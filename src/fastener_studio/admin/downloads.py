"""Persistent STEP-download event history.

The database is deliberately independent of the CAD artifact cache.  Writes use
short-lived SQLite connections with WAL and a busy timeout so concurrent
downloads do not lose events or block a valid response.
"""
from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)

DB_FILENAME = "step-downloads.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS step_download_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_at_utc TEXT NOT NULL,
    dataset_id TEXT NOT NULL,
    dataset_revision TEXT,
    standard_designation TEXT,
    diameter_mm TEXT,
    pitch_mm TEXT,
    nominal_length_mm TEXT,
    thread_appearance TEXT,
    filename TEXT NOT NULL,
    bytes INTEGER NOT NULL,
    sha256 TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_step_download_events_occurred
    ON step_download_events(occurred_at_utc);
"""


@dataclass(frozen=True, slots=True)
class DownloadEvent:
    occurred_at_utc: str
    dataset_id: str
    dataset_revision: str | None
    standard_designation: str | None
    diameter_mm: str | None
    pitch_mm: str | None
    nominal_length_mm: str | None
    thread_appearance: str | None
    filename: str
    bytes: int
    sha256: str


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class DownloadEventStore:
    def __init__(self, directory: Path, *, logger: logging.Logger | None = None) -> None:
        self.directory = Path(directory)
        self.path = self.directory / DB_FILENAME
        self.logger = logger or LOGGER
        self.available = False
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            with self._session() as connection:
                connection.executescript(SCHEMA)
                connection.execute("PRAGMA user_version = 1")
            self.available = True
        except Exception:
            self.logger.exception("Could not initialise download-event database at %s", self.path)

    @contextmanager
    def _session(self):
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = NORMAL")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def record(self, event: DownloadEvent) -> None:
        if not self.available:
            raise RuntimeError("download-event database is unavailable")
        with self._session() as connection:
            connection.execute(
                """
                INSERT INTO step_download_events (
                    occurred_at_utc, dataset_id, dataset_revision, standard_designation,
                    diameter_mm, pitch_mm, nominal_length_mm, thread_appearance,
                    filename, bytes, sha256
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.occurred_at_utc,
                    event.dataset_id,
                    event.dataset_revision,
                    event.standard_designation,
                    event.diameter_mm,
                    event.pitch_mm,
                    event.nominal_length_mm,
                    event.thread_appearance,
                    event.filename,
                    event.bytes,
                    event.sha256,
                ),
            )

    @staticmethod
    def _filter_sql(start: str, end: str) -> tuple[str, tuple[str, str]]:
        return (
            "substr(occurred_at_utc, 1, 10) >= ? AND substr(occurred_at_utc, 1, 10) <= ?",
            (start, end),
        )

    def summary(self, start: str, end: str) -> dict[str, Any]:
        if not self.available:
            return {"total": 0, "bytes": 0, "breakdown": []}
        where, params = self._filter_sql(start, end)
        with self._session() as connection:
            total_row = connection.execute(
                f"SELECT COUNT(*) AS total, COALESCE(SUM(bytes), 0) AS bytes "
                f"FROM step_download_events WHERE {where}",
                params,
            ).fetchone()
            rows = connection.execute(
                f"""
                SELECT dataset_id, dataset_revision, standard_designation,
                       diameter_mm, pitch_mm, nominal_length_mm, thread_appearance,
                       COUNT(*) AS downloads, COALESCE(SUM(bytes), 0) AS bytes
                FROM step_download_events
                WHERE {where}
                GROUP BY dataset_id, dataset_revision, standard_designation,
                         diameter_mm, pitch_mm, nominal_length_mm, thread_appearance
                ORDER BY downloads DESC, dataset_id, diameter_mm, nominal_length_mm,
                         thread_appearance
                """,
                params,
            ).fetchall()
        return {
            "total": int(total_row["total"]),
            "bytes": int(total_row["bytes"]),
            "breakdown": [dict(row) for row in rows],
        }

    def lifetime_summary(self) -> dict[str, int]:
        if not self.available:
            return {"total": 0, "simplified": 0, "visual": 0}
        with self._session() as connection:
            row = connection.execute(
                """
                SELECT COUNT(*) AS total,
                       COALESCE(SUM(CASE WHEN thread_appearance = 'simplified' THEN 1 ELSE 0 END), 0) AS simplified,
                       COALESCE(SUM(CASE WHEN thread_appearance = 'visual' THEN 1 ELSE 0 END), 0) AS visual
                FROM step_download_events
                """
            ).fetchone()
        return {
            "total": int(row["total"]),
            "simplified": int(row["simplified"]),
            "visual": int(row["visual"]),
        }

    def events(self, start: str, end: str, *, page: int, page_size: int) -> dict[str, Any]:
        if not self.available:
            return {"total": 0, "page": page, "page_size": page_size, "events": []}
        where, params = self._filter_sql(start, end)
        offset = (page - 1) * page_size
        with self._session() as connection:
            total = int(
                connection.execute(
                    f"SELECT COUNT(*) AS total FROM step_download_events WHERE {where}",
                    params,
                ).fetchone()["total"]
            )
            rows = connection.execute(
                f"""
                SELECT id, occurred_at_utc, dataset_id, dataset_revision,
                       standard_designation, diameter_mm, pitch_mm, nominal_length_mm,
                       thread_appearance, filename, bytes, sha256
                FROM step_download_events
                WHERE {where}
                ORDER BY id DESC
                LIMIT ? OFFSET ?
                """,
                (*params, page_size, offset),
            ).fetchall()
        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "events": [dict(row) for row in rows],
        }

    def all_events(self, start: str, end: str) -> list[dict[str, Any]]:
        if not self.available:
            return []
        where, params = self._filter_sql(start, end)
        with self._session() as connection:
            rows = connection.execute(
                f"""
                SELECT id, occurred_at_utc, dataset_id, dataset_revision,
                       standard_designation, diameter_mm, pitch_mm, nominal_length_mm,
                       thread_appearance, filename, bytes, sha256
                FROM step_download_events
                WHERE {where}
                ORDER BY id ASC
                """,
                params,
            ).fetchall()
        return [dict(row) for row in rows]
