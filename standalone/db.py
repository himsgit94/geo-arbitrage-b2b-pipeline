"""Lightweight SQLite persistence for standalone pipeline runs."""

import json
import sqlite3
from pathlib import Path
from typing import Optional


class PipelineDB:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path))
        self.conn.row_factory = sqlite3.Row
        self._init_tables()

    def _init_tables(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                niche_id TEXT NOT NULL,
                engine TEXT NOT NULL,
                scouted_count INTEGER DEFAULT 0,
                qualified_count INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS prospects (
                slug TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                company_name TEXT NOT NULL,
                website TEXT NOT NULL,
                country TEXT,
                icp_score INTEGER DEFAULT 0,
                qualified INTEGER DEFAULT 0,
                recommended_retainer_usd INTEGER DEFAULT 0,
                status TEXT DEFAULT 'pending',
                prospect_json TEXT,
                audit_json TEXT,
                outreach_json TEXT,
                FOREIGN KEY (run_id) REFERENCES runs(run_id)
            );
            """
        )
        self.conn.commit()

    def slug_exists(self, slug: str) -> bool:
        row = self.conn.execute("SELECT 1 FROM prospects WHERE slug = ?", (slug,)).fetchone()
        return row is not None

    def save_run(
        self,
        run_id: str,
        created_at: str,
        niche_id: str,
        engine: str,
        scouted_count: int,
        qualified_count: int,
    ) -> None:
        self.conn.execute(
            """
            INSERT OR REPLACE INTO runs (run_id, created_at, niche_id, engine, scouted_count, qualified_count)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (run_id, created_at, niche_id, engine, scouted_count, qualified_count),
        )
        self.conn.commit()

    def save_prospect(
        self,
        run_id: str,
        prospect: dict,
        audit: dict,
        outreach: Optional[dict],
        status: str = "pending",
    ) -> None:
        self.conn.execute(
            """
            INSERT OR REPLACE INTO prospects (
                slug, run_id, company_name, website, country, icp_score, qualified,
                recommended_retainer_usd, status, prospect_json, audit_json, outreach_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                prospect["slug"],
                run_id,
                prospect["company_name"],
                prospect["website"],
                prospect.get("country", ""),
                int(audit.get("icp_score", 0)),
                1 if audit.get("qualified") else 0,
                int(audit.get("recommended_retainer_usd", 0)),
                status,
                json.dumps(prospect),
                json.dumps(audit),
                json.dumps(outreach) if outreach else None,
            ),
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()
