"""Long-term memory: a SQLite store of every PRD analysis.

How the agents use it:
  * Agent 1 - "lessons learned": the gap categories Agent 2 found in Agent 1's first pass in earlier
    runs. Agent 1 applies the matching QA technique up front next time, so fewer gaps are found.
  * Agent 2 - clarifications that stay unresolved across runs of the same PRD are escalated to High.
  * Both    - when the same PRD is uploaded again, the requirements that were added, removed or changed
    since the last run are reported.
Use ":memory:" for a throw-away store (`--no-memory`).
"""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from taas_pipeline.models import ACTIONABLE, AnalysisResult, Requirement

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT NOT NULL, finished_at TEXT, prd_name TEXT, prd_hash TEXT,
    mode TEXT, requirements INTEGER DEFAULT 0, initial_test_cases INTEGER DEFAULT 0, final_test_cases INTEGER DEFAULT 0,
    round1_gaps INTEGER DEFAULT 0, resolved_gaps INTEGER DEFAULT 0, open_gaps INTEGER DEFAULT 0,
    round1_coverage REAL DEFAULT 0, final_coverage REAL DEFAULT 0, lessons_applied TEXT DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS requirements (
    run_id INTEGER, prd_name TEXT, req_id TEXT, text TEXT, type TEXT, status TEXT
);
CREATE TABLE IF NOT EXISTS gaps (
    run_id INTEGER, prd_name TEXT, round INTEGER, gap_id TEXT, req_id TEXT, category TEXT, scenario TEXT,
    priority TEXT, status TEXT
);
"""
LEARNABLE = ACTIONABLE - {"Duplicate / overlap", "Uncovered requirement"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class LongTermMemory:
    def __init__(self, db_path: Path | str) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    @property
    def persistent(self) -> bool:
        return self.db_path != ":memory:"

    def close(self) -> None:
        self.conn.close()

    def _rows(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    # ------------------------------------------------------------------ writes
    def start_run(self, prd_name: str, prd_hash: str, mode: str) -> int:
        cur = self.conn.execute("INSERT INTO runs (started_at, prd_name, prd_hash, mode) VALUES (?, ?, ?, ?)",
                                (_now(), prd_name, prd_hash, mode))
        self.conn.commit()
        return int(cur.lastrowid)

    def save_result(self, result: AnalysisResult, initial_count: int) -> None:
        rid, prd = result.run_id, result.prd_name
        self.conn.executemany("INSERT INTO requirements VALUES (?, ?, ?, ?, ?, ?)",
                              [(rid, prd, r.id, r.text, r.type, r.status) for r in result.requirements])
        self.conn.executemany("INSERT INTO gaps VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                              [(rid, prd, g.round, g.id, g.req_id, g.category, g.missing_scenario, g.priority,
                                g.status) for g in result.gaps])
        first = [g for g in result.gaps if g.round == 1]
        self.conn.execute(
            "UPDATE runs SET finished_at = ?, requirements = ?, initial_test_cases = ?, final_test_cases = ?, "
            "round1_gaps = ?, resolved_gaps = ?, open_gaps = ?, round1_coverage = ?, final_coverage = ?, "
            "lessons_applied = ? WHERE id = ?",
            (_now(), len(result.requirements), initial_count, len(result.final_test_cases), len(first),
             sum(g.status == "Resolved" for g in result.gaps), len(result.open_gaps),
             result.rounds[0].coverage_pct if result.rounds else 0,
             result.rounds[-1].coverage_pct if result.rounds else 0, json.dumps(result.lessons_applied), rid))
        self.conn.commit()

    def reset(self) -> None:
        for table in ("runs", "requirements", "gaps"):
            self.conn.execute(f"DELETE FROM {table}")
        self.conn.execute("DELETE FROM sqlite_sequence WHERE name = 'runs'")
        self.conn.commit()

    # ------------------------------------------------------------------ reads used by the agents
    def finished_runs(self) -> list[dict[str, Any]]:
        return self._rows("SELECT * FROM runs WHERE finished_at IS NOT NULL ORDER BY id")

    def lessons(self, exclude_run: int | None = None) -> dict[str, int]:
        """Gap category -> number of earlier runs in which Agent 2 found it in Agent 1's FIRST pass."""
        rows = self._rows(
            "SELECT g.category, COUNT(DISTINCT g.run_id) AS runs FROM gaps g JOIN runs r ON r.id = g.run_id "
            "WHERE g.round = 1 AND r.finished_at IS NOT NULL AND g.run_id != ? GROUP BY g.category",
            (exclude_run or -1,))
        return {r["category"]: r["runs"] for r in rows if r["category"] in LEARNABLE}

    def ambiguity_history(self, prd_name: str, exclude_run: int | None = None) -> dict[tuple[str, str], list[int]]:
        """(req_id, quoted term) -> earlier runs of the same PRD where it was flagged and not resolved."""
        rows = self._rows("SELECT run_id, req_id, scenario FROM gaps WHERE prd_name = ? AND category = "
                          "'Ambiguous requirement' AND run_id != ? ORDER BY run_id", (prd_name, exclude_run or -1))
        out: dict[tuple[str, str], list[int]] = defaultdict(list)
        for r in rows:
            if r["run_id"] not in out[(r["req_id"], r["scenario"])]:
                out[(r["req_id"], r["scenario"])].append(r["run_id"])
        return dict(out)

    def prd_changes(self, prd_name: str, requirements: list[Requirement], exclude_run: int) -> dict[str, list[str]]:
        prev = self._rows("SELECT MAX(id) AS id FROM runs WHERE prd_name = ? AND id != ? AND finished_at IS NOT NULL",
                          (prd_name, exclude_run))[0]["id"]
        if prev is None:
            return {}
        old = {r["req_id"]: r["text"] for r in self._rows("SELECT req_id, text FROM requirements WHERE run_id = ?",
                                                           (prev,))}
        new = {r.id: r.text for r in requirements}
        return {
            "previous_run": [str(prev)],
            "added": sorted(set(new) - set(old)),
            "removed": sorted(set(old) - set(new)),
            "changed": sorted(k for k in set(old) & set(new) if old[k] != new[k]),
        }

    # ------------------------------------------------------------------ evidence
    def gaps_by_category(self, run_id: int, round_no: int = 1) -> dict[str, int]:
        rows = self._rows("SELECT category, COUNT(*) AS n FROM gaps WHERE run_id = ? AND round = ? GROUP BY category",
                          (run_id, round_no))
        return {r["category"]: r["n"] for r in rows}

    def compare_runs(self, run_a: int, run_b: int) -> dict[str, Any]:
        runs = {r["id"]: r for r in self.finished_runs()}
        if run_a not in runs or run_b not in runs:
            raise ValueError(f"Unknown run id(s) {run_a}, {run_b}. Known: {sorted(runs)}")
        a, b = runs[run_a], runs[run_b]
        cats = sorted(set(self.gaps_by_category(run_a)) | set(self.gaps_by_category(run_b)))
        return {
            "run_a": a, "run_b": b,
            "agent1_first_pass_test_cases": [a["initial_test_cases"], b["initial_test_cases"]],
            "agent2_round1_gaps": [a["round1_gaps"], b["round1_gaps"]],
            "round1_coverage_pct": [a["round1_coverage"], b["round1_coverage"]],
            "gaps_by_category": {c: [self.gaps_by_category(run_a).get(c, 0), self.gaps_by_category(run_b).get(c, 0)]
                                 for c in cats},
            "lessons_applied_in_b": json.loads(b["lessons_applied"]),
        }

    def snapshot(self) -> dict[str, Any]:
        last = self.finished_runs()[-1]["id"] if self.finished_runs() else None
        return {
            "generated_at": _now(),
            "runs": self.finished_runs(),
            "lessons_learned": self.lessons(),
            "latest_round1_gaps_by_category": self.gaps_by_category(last) if last else {},
        }

    def export_snapshot(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.snapshot(), indent=2, default=str), encoding="utf-8")
