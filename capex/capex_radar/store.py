"""SQLite 저장소. 받아온 원자료와 매 실행 결과(스냅샷)를 쌓아 변화 추적에 씁니다."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS series(
  company_id TEXT, metric TEXT, kind TEXT, start TEXT, end TEXT, value REAL,
  currency TEXT, tag TEXT, source TEXT, fetched_at TEXT,
  PRIMARY KEY(company_id, metric, kind, end));
CREATE TABLE IF NOT EXISTS macro(key TEXT, date TEXT, value REAL, source TEXT, fetched_at TEXT, PRIMARY KEY(key, date));
CREATE TABLE IF NOT EXISTS fx(ccy TEXT, date TEXT, per_usd REAL, PRIMARY KEY(ccy, date));
CREATE TABLE IF NOT EXISTS snapshots(run_at TEXT PRIMARY KEY, payload TEXT);
CREATE TABLE IF NOT EXISTS fetch_log(run_at TEXT, company_id TEXT, source TEXT, status TEXT, message TEXT);
"""


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    # 원자료 -------------------------------------------------------------
    def put_series(self, company_id: str, metric: str, data: dict, source: str) -> int:
        n = 0
        t = now()
        for kind, key in (("Q", "quarters"), ("A", "annual")):
            for e in data.get(key, []):
                self.db.execute(
                    "INSERT OR REPLACE INTO series VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (company_id, metric, kind, e["start"], e["end"], e["val"], data["currency"], data.get("tag"), source, t),
                )
                n += 1
        self.db.commit()
        return n

    def get_series(self, company_id: str, metric: str) -> dict | None:
        rows = self.db.execute(
            "SELECT * FROM series WHERE company_id=? AND metric=? ORDER BY end", (company_id, metric)
        ).fetchall()
        if not rows:
            return None
        out = {"currency": rows[0]["currency"], "tag": rows[0]["tag"], "source": rows[0]["source"],
               "fetched_at": max(r["fetched_at"] for r in rows), "quarters": [], "annual": []}
        for r in rows:
            out["quarters" if r["kind"] == "Q" else "annual"].append({"start": r["start"], "end": r["end"], "val": r["value"]})
        return out

    def complete_years(self, company_id: str) -> set[int]:
        """매출·CapEx 모두 1~4분기가 저장된 연도."""
        rows = self.db.execute("SELECT metric, end FROM series WHERE company_id=? AND kind='Q'", (company_id,)).fetchall()
        have: dict[tuple[str, int], set[str]] = {}
        for r in rows:
            have.setdefault((r["metric"], int(r["end"][:4])), set()).add(r["end"][5:])
        full = {"03-31", "06-30", "09-30", "12-31"}
        years = {y for (m, y) in have}
        return {y for y in years if all(full <= have.get((m, y), set()) for m in ("revenue", "capex"))}

    def put_macro(self, key: str, date: str, value: float, source: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO macro VALUES(?,?,?,?,?)", (key, date, value, source, now()))
        self.db.commit()

    def macro_latest(self, key: str) -> dict | None:
        r = self.db.execute("SELECT * FROM macro WHERE key=? ORDER BY date DESC LIMIT 1", (key,)).fetchone()
        return dict(r) if r else None

    def put_fx(self, ccy: str, date: str, per_usd: float) -> None:
        self.db.execute("INSERT OR REPLACE INTO fx VALUES(?,?,?)", (ccy, date, per_usd))
        self.db.commit()

    def fx_latest(self, ccy: str) -> dict | None:
        r = self.db.execute("SELECT * FROM fx WHERE ccy=? ORDER BY date DESC LIMIT 1", (ccy,)).fetchone()
        return dict(r) if r else None

    def log(self, run_at: str, company_id: str, source: str, status: str, message: str = "") -> None:
        self.db.execute("INSERT INTO fetch_log VALUES(?,?,?,?,?)", (run_at, company_id, source, status, message[:500]))
        self.db.commit()

    # 스냅샷 -------------------------------------------------------------
    def save_snapshot(self, run_at: str, payload: dict) -> None:
        self.db.execute("INSERT OR REPLACE INTO snapshots VALUES(?,?)", (run_at, json.dumps(payload, ensure_ascii=False)))
        self.db.commit()

    def last_snapshot(self, before: str | None = None) -> dict | None:
        q = "SELECT payload FROM snapshots" + (" WHERE run_at < ?" if before else "") + " ORDER BY run_at DESC LIMIT 1"
        r = self.db.execute(q, (before,) if before else ()).fetchone()
        return json.loads(r["payload"]) if r else None
