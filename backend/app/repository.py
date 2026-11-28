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

# Saved LLM output, one row per client per version of their text. Not part of the seed.
LLM_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS llm_signals (
  client_id TEXT NOT NULL REFERENCES clients(id),
  input_hash TEXT NOT NULL,
  provider TEXT NOT NULL,
  model TEXT NOT NULL,
  payload JSONB NOT NULL,
  input_tokens INT NOT NULL DEFAULT 0,
  output_tokens INT NOT NULL DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (client_id, input_hash)
);
ALTER TABLE llm_signals ENABLE ROW LEVEL SECURITY;
"""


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
            if conn.execute("SELECT to_regclass('public.deals')").fetchone()[0] is None:
                for name in ("seed.sql", "security.sql"):
                    conn.execute((data_dir / name).read_text())
            conn.execute(LLM_TABLE_SQL)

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

    def get_llm(self, client_id: str, input_hash: str) -> dict | None:
        with self.pool.connection() as conn:
            return conn.execute("SELECT payload, input_tokens, output_tokens FROM llm_signals "
                                "WHERE client_id = %s AND input_hash = %s", (client_id, input_hash)).fetchone()

    def put_llm(self, client_id, input_hash, provider, model, payload, t_in, t_out) -> None:
        from psycopg.types.json import Jsonb

        with self.pool.connection() as conn:
            conn.execute("INSERT INTO llm_signals (client_id, input_hash, provider, model, payload, input_tokens, output_tokens) "
                         "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (client_id, input_hash) DO UPDATE "
                         "SET payload = EXCLUDED.payload, input_tokens = EXCLUDED.input_tokens, "
                         "output_tokens = EXCLUDED.output_tokens, created_at = now()",
                         (client_id, input_hash, provider, model, Jsonb(payload), t_in, t_out))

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
        self.llm: dict = {}

    def snapshot(self) -> dict:
        return json.loads(json.dumps(self.data))

    def add_feedback(self, client_id, deal_id, reaction, comment) -> dict:
        row = {"id": len(self.data["feedback"]) + 1, "client_id": client_id, "deal_id": deal_id,
               "reaction": reaction, "comment": comment or "", "created_at": date.today().isoformat()}
        self.data["feedback"].append(row)
        return dict(row)

    def get_llm(self, client_id, input_hash):
        return self.llm.get((client_id, input_hash))

    def put_llm(self, client_id, input_hash, provider, model, payload, t_in, t_out):
        self.llm[(client_id, input_hash)] = {"payload": payload, "input_tokens": t_in, "output_tokens": t_out}

    def exists(self, table, key) -> bool:
        return any(r["id"] == key for r in self.data[table])

    def health(self) -> bool:
        return True
