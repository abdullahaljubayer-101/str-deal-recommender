"""Data access. Postgres in the app, JSON files in tests.

Both return the same "snapshot": plain dicts shaped like the seed JSON, so the
engine never knows where the data came from.
"""

from __future__ import annotations

import json
import os
import time
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

TABLES = ("markets", "deals", "clients", "feedback", "call_summaries")


def _clean(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, list):
        return [_clean(v) for v in value]
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    return value


class PostgresRepository:
    def __init__(self, database_url: str):
        import psycopg
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        self.database_url = database_url
        self._cache: tuple[float, str] | None = None
        self.ensure_seeded()
        self.pool = ConnectionPool(database_url, min_size=1, max_size=5,
                                   kwargs={"row_factory": dict_row, "prepare_threshold": None}, open=True)

    def ensure_seeded(self) -> None:
        """Load seed.sql into an empty database (for example a new Supabase project).

        Local Docker Postgres is seeded by its init scripts, so this does nothing there.
        """
        import psycopg

        data_dir = Path(os.getenv("DATA_DIR", Path(__file__).resolve().parents[2] / "data"))
        with psycopg.connect(self.database_url, autocommit=True) as conn:
            if conn.execute("SELECT to_regclass('public.deals')").fetchone()[0] is not None:
                return
            for name in ("seed.sql", "security.sql"):
                conn.execute((data_dir / name).read_text())

    # All five tables in one round trip. A remote database (Supabase) is ~250 ms away
    # from Dhaka, so five separate queries made every page slow.
    SNAPSHOT_SQL = """
        SELECT json_build_object(
          'markets',        (SELECT coalesce(json_agg(t ORDER BY t.id), '[]') FROM markets t),
          'deals',          (SELECT coalesce(json_agg(t ORDER BY t.id), '[]') FROM deals t),
          'clients',        (SELECT coalesce(json_agg(t ORDER BY t.id), '[]') FROM clients t),
          'feedback',       (SELECT coalesce(json_agg(t ORDER BY t.created_at, t.id), '[]') FROM feedback t),
          'call_summaries', (SELECT coalesce(json_agg(t ORDER BY t.call_date, t.id), '[]') FROM call_summaries t)
        ) AS snap
    """
    CACHE_SECONDS = 60  # data only changes through this API, which clears the cache on write

    def snapshot(self) -> dict:
        now = time.monotonic()
        if self._cache and now - self._cache[0] < self.CACHE_SECONDS:
            return json.loads(self._cache[1])
        with self.pool.connection() as conn:
            snap = conn.execute(self.SNAPSHOT_SQL).fetchone()["snap"]
        raw = json.dumps(snap)
        self._cache = (now, raw)
        return json.loads(raw)

    def add_feedback(self, client_id: str, deal_id: str, reaction: str, comment: str | None) -> dict:
        with self.pool.connection() as conn:
            row = conn.execute(
                "INSERT INTO feedback (client_id, deal_id, reaction, comment, created_at) "
                "VALUES (%s, %s, %s, %s, CURRENT_DATE) RETURNING *",
                (client_id, deal_id, reaction, comment or ""),
            ).fetchone()
        self._cache = None  # next read sees the new feedback
        return _clean(dict(row))

    def exists(self, table: str, key: str) -> bool:
        with self.pool.connection() as conn:
            return conn.execute(f"SELECT 1 FROM {table} WHERE id = %s", (key,)).fetchone() is not None

    def health(self) -> bool:
        with self.pool.connection() as conn:
            return conn.execute("SELECT 1").fetchone() is not None


class JsonRepository:
    """In-memory copy of the seed JSON. Used by the tests (no database needed)."""

    def __init__(self, data_dir: str | Path):
        data_dir = Path(data_dir)
        self.data = {t: json.loads((data_dir / f"{t}.json").read_text()) for t in TABLES}
        for i, f in enumerate(self.data["feedback"], 1):
            f.setdefault("id", i)

    def snapshot(self) -> dict:
        return json.loads(json.dumps(self.data))

    def add_feedback(self, client_id, deal_id, reaction, comment) -> dict:
        row = {"id": len(self.data["feedback"]) + 1, "client_id": client_id, "deal_id": deal_id,
               "reaction": reaction, "comment": comment or "", "created_at": date.today().isoformat()}
        self.data["feedback"].append(row)
        return dict(row)

    def exists(self, table, key) -> bool:
        return any(r["id"] == key for r in self.data[table])

    def health(self) -> bool:
        return True
