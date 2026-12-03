"""SQLite store: one row per filing, one row per published summary."""
import json
import sqlite3
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS filings(
  id TEXT PRIMARY KEY, symbol TEXT, payload TEXT, status TEXT, note TEXT,
  attempts INTEGER DEFAULT 0, sha256 TEXT, text_path TEXT);
CREATE TABLE IF NOT EXISTS summaries(
  seq INTEGER PRIMARY KEY AUTOINCREMENT, filing_id TEXT UNIQUE, symbol TEXT,
  json TEXT, markdown TEXT);
"""


@contextmanager
def connect():
    config.DATA.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(config.DATA / "concall.db", timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    try:
        with con:
            yield con
    finally:
        con.close()


def add_filing(filing: dict) -> None:
    """Record a newly seen filing; already-known ids are ignored (first level of de-dup)."""
    with connect() as con:
        con.execute(
            "INSERT OR IGNORE INTO filings(id, symbol, payload, status) VALUES(?,?,?,'new')",
            (filing["id"], filing["symbol"], json.dumps(filing)),
        )


def pending():
    """New filings plus failed ones that still have retries left, newest first."""
    with connect() as con:
        rows = con.execute(
            "SELECT * FROM filings WHERE status='new' OR (status='failed' AND attempts<?)",
            (config.MAX_ATTEMPTS,),
        ).fetchall()
    return sorted((dict(r) for r in rows), key=lambda r: json.loads(r["payload"])["filed_at"], reverse=True)


def update(filing_id: str, **fields) -> None:
    columns = ", ".join(f"{k}=?" for k in fields)
    with connect() as con:
        con.execute(f"UPDATE filings SET {columns} WHERE id=?", (*fields.values(), filing_id))


def processed_documents(symbol: str):
    with connect() as con:
        return [dict(r) for r in con.execute(
            "SELECT id, sha256, text_path FROM filings WHERE symbol=? AND status='done'", (symbol,))]


def save_summary(filing_id: str, symbol: str, data: dict, markdown: str) -> None:
    with connect() as con:
        con.execute(
            "INSERT OR REPLACE INTO summaries(filing_id, symbol, json, markdown) VALUES(?,?,?,?)",
            (filing_id, symbol, json.dumps(data, ensure_ascii=False), markdown),
        )


def summaries_after(seq: int):
    with connect() as con:
        rows = con.execute("SELECT * FROM summaries WHERE seq>? ORDER BY seq", (seq,)).fetchall()
    return [{"seq": r["seq"], "summary": json.loads(r["json"]), "markdown": r["markdown"]} for r in rows]


def latest_seq() -> int:
    with connect() as con:
        return con.execute("SELECT COALESCE(MAX(seq),0) FROM summaries").fetchone()[0]


def status_counts():
    with connect() as con:
        return {r[0]: r[1] for r in con.execute("SELECT status, COUNT(*) FROM filings GROUP BY status")}


def problems():
    with connect() as con:
        return [dict(r) for r in con.execute(
            "SELECT symbol, status, note, attempts FROM filings WHERE status IN ('failed','audio_only','skipped')")]
