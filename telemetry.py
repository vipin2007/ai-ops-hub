"""SQLite telemetry store and cost calculator for AI Ops Hub.

Tracks LLM calls, token counts, estimated USD spend, latency, errors, and
user feedback so /stats, /logs, and /dashboard/insights can aggregate them.
"""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).parent / "telemetry.db"

# Approximate USD per 1M tokens (update as provider pricing changes)
MODEL_PRICING_PER_1M = {
    "claude-3-5-sonnet-latest": {"input": 3.00, "output": 15.00},
    "claude-3-5-haiku-latest": {"input": 0.80, "output": 4.00},
    "gemini-2.5-flash": {"input": 0.15, "output": 0.60},
    "gemini-2.5-pro": {"input": 1.25, "output": 10.00},
}


def init_db() -> None:
    """Initialize SQLite schema for LLM/agent telemetry logs.

    Safe to call on every startup; uses CREATE TABLE IF NOT EXISTS so existing
    rows and feedback labels are preserved.
    """
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS llm_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                team TEXT DEFAULT 'default',
                agent_name TEXT NOT NULL,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                input_tokens INTEGER DEFAULT 0,
                output_tokens INTEGER DEFAULT 0,
                total_tokens INTEGER DEFAULT 0,
                estimated_cost_usd REAL DEFAULT 0.0,
                latency_ms INTEGER DEFAULT 0,
                status TEXT NOT NULL,
                error_message TEXT,
                feedback TEXT
            )
            """
        )


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Estimate USD spend from per-1M token rates; returns 0.0 for unknown models."""
    pricing = MODEL_PRICING_PER_1M.get(model)
    if not pricing:
        return 0.0
    input_cost = (input_tokens / 1_000_000) * pricing["input"]
    output_cost = (output_tokens / 1_000_000) * pricing["output"]
    return round(input_cost + output_cost, 6)


def log_llm_call(
    *,
    team: str = "default",
    agent_name: str = "llm-switcher",
    provider: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    latency_ms: int,
    status: str,
    error_message: str | None = None,
) -> int:
    """Insert one telemetry row into SQLite and return its ID."""
    total_tokens = input_tokens + output_tokens
    cost = estimate_cost(model, input_tokens, output_tokens)
    timestamp = datetime.now(timezone.utc).isoformat()

    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            """
            INSERT INTO llm_logs (
                timestamp, team, agent_name, provider, model,
                input_tokens, output_tokens, total_tokens,
                estimated_cost_usd, latency_ms, status, error_message
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                timestamp,
                team,
                agent_name,
                provider,
                model,
                input_tokens,
                output_tokens,
                total_tokens,
                cost,
                latency_ms,
                status,
                error_message,
            ),
        )
        return int(cur.lastrowid)


def record_feedback(log_id: int, feedback: str) -> bool:
    """Persist quality feedback ('up'/'down') for a row; False if log_id is missing."""
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "UPDATE llm_logs SET feedback = ? WHERE id = ?",
            (feedback, log_id),
        )
        return cur.rowcount > 0


def get_summary_stats() -> dict:
    """Compute overall totals and per-(agent, provider, model) rollups for dashboards."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT
                agent_name,
                provider,
                model,
                COUNT(*) AS total_calls,
                SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) AS success_calls,
                SUM(CASE WHEN status != 'success' THEN 1 ELSE 0 END) AS error_calls,
                SUM(input_tokens) AS total_input_tokens,
                SUM(output_tokens) AS total_output_tokens,
                SUM(total_tokens) AS total_tokens,
                ROUND(SUM(estimated_cost_usd), 6) AS total_cost_usd,
                ROUND(AVG(latency_ms), 1) AS avg_latency_ms,
                SUM(CASE WHEN feedback = 'up' THEN 1 ELSE 0 END) AS thumbs_up,
                SUM(CASE WHEN feedback = 'down' THEN 1 ELSE 0 END) AS thumbs_down
            FROM llm_logs
            GROUP BY agent_name, provider, model
            ORDER BY total_calls DESC
            """
        ).fetchall()

        totals_row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_calls,
                COALESCE(SUM(total_tokens), 0) AS total_tokens,
                ROUND(COALESCE(SUM(estimated_cost_usd), 0.0), 6) AS total_cost_usd,
                ROUND(COALESCE(AVG(latency_ms), 0.0), 1) AS avg_latency_ms
            FROM llm_logs
            """
        ).fetchone()

    return {
        "totals": dict(totals_row) if totals_row else {},
        "breakdown": [dict(row) for row in rows],
    }


def get_recent_logs(limit: int = 25) -> list[dict]:
    """Return the most recent LLM telemetry entries."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM llm_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]
