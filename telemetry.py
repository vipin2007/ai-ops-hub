"""Telemetry, cost-tracking, and persistence layer for AI Ops Hub.

Supports PostgreSQL when DATABASE_URL is set (e.g., on Render) and automatically
falls back to local SQLite (telemetry.db) for zero-config local development.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Optional PostgreSQL driver (only required when DATABASE_URL is configured)
try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover
    psycopg = None  # type: ignore[assignment]
    dict_row = None  # type: ignore[assignment]

DB_PATH = Path(os.getenv("TELEMETRY_DB_PATH", "telemetry.db"))
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

# Normalize legacy postgres:// URLs for psycopg compatibility
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

USE_POSTGRES = bool(DATABASE_URL)

# USD cost per 1M tokens: (input_per_1m, output_per_1m)
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    # Google Gemini
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-3.5-flash-lite": (0.10, 0.40),
    # OpenAI
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4.1": (2.00, 8.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1-nano": (0.10, 0.40),
    # Anthropic Claude
    "claude-3-5-sonnet-latest": (3.00, 15.00),
    "claude-3-5-haiku-latest": (0.80, 4.00),
    "claude-3-7-sonnet-latest": (3.00, 15.00),
    "claude-sonnet-4-0": (3.00, 15.00),
}


def _placeholder() -> str:
    """Return the SQL parameter placeholder for the active DB engine."""
    return "%s" if USE_POSTGRES else "?"


def _get_connection():
    """Open a connection to PostgreSQL (if DATABASE_URL is set) or SQLite."""
    if USE_POSTGRES:
        if psycopg is None:
            raise RuntimeError(
                "DATABASE_URL is set, but 'psycopg' is not installed. "
                "Install it with: pip install 'psycopg[binary]'"
            )
        return psycopg.connect(DATABASE_URL, row_factory=dict_row)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create the llm_calls table if it does not already exist."""
    if USE_POSTGRES:
        ddl = """
        CREATE TABLE IF NOT EXISTS llm_calls (
            id SERIAL PRIMARY KEY,
            created_at TEXT NOT NULL,
            team TEXT NOT NULL,
            agent_name TEXT NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            total_tokens INTEGER NOT NULL DEFAULT 0,
            estimated_cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
            latency_ms INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL,
            error_message TEXT,
            feedback TEXT
        )
        """
    else:
        ddl = """
        CREATE TABLE IF NOT EXISTS llm_calls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            team TEXT NOT NULL,
            agent_name TEXT NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            total_tokens INTEGER NOT NULL DEFAULT 0,
            estimated_cost_usd REAL NOT NULL DEFAULT 0.0,
            latency_ms INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL,
            error_message TEXT,
            feedback TEXT
        )
        """

    with _get_connection() as conn:
        with closing(conn.cursor()) as cur:
            cur.execute(ddl)
        conn.commit()


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Estimate USD cost for a single LLM call using per-1M token rates."""
    if not model:
        return 0.0
    key = model.strip().lower()
    rates = MODEL_PRICING_PER_1M.get(key)
    if not rates:
        for known_model, known_rates in MODEL_PRICING_PER_1M.items():
            if key.startswith(known_model):
                rates = known_rates
                break
    if not rates:
        return 0.0

    in_rate, out_rate = rates
    cost = (max(0, input_tokens) / 1_000_000) * in_rate + (
        max(0, output_tokens) / 1_000_000
    ) * out_rate
    return round(cost, 8)


def log_llm_call(
    *,
    team: str = "default",
    agent_name: str = "unknown-agent",
    provider: str = "custom",
    model: str = "unknown",
    input_tokens: int = 0,
    output_tokens: int = 0,
    latency_ms: int = 0,
    status: str = "success",
    error_message: str | None = None,
    feedback: str | None = None,
) -> int:
    """Insert a single telemetry record and return its generated row ID."""
    created_at = datetime.now(timezone.utc).isoformat()
    in_tok = max(0, int(input_tokens))
    out_tok = max(0, int(output_tokens))
    total_tok = in_tok + out_tok
    est_cost = estimate_cost(model, in_tok, out_tok)
    p = _placeholder()

    values = (
        created_at,
        team,
        agent_name,
        provider,
        model,
        in_tok,
        out_tok,
        total_tok,
        est_cost,
        max(0, int(latency_ms)),
        status,
        error_message,
        feedback,
    )

    with _get_connection() as conn:
        with closing(conn.cursor()) as cur:
            if USE_POSTGRES:
                cur.execute(
                    f"""
                    INSERT INTO llm_calls (
                        created_at, team, agent_name, provider, model,
                        input_tokens, output_tokens, total_tokens,
                        estimated_cost_usd, latency_ms, status, error_message, feedback
                    )
                    VALUES ({", ".join([p] * 13)})
                    RETURNING id
                    """,
                    values,
                )
                row = cur.fetchone()
                row_id = int(row["id"]) if row else 0
            else:
                cur.execute(
                    f"""
                    INSERT INTO llm_calls (
                        created_at, team, agent_name, provider, model,
                        input_tokens, output_tokens, total_tokens,
                        estimated_cost_usd, latency_ms, status, error_message, feedback
                    )
                    VALUES ({", ".join([p] * 13)})
                    """,
                    values,
                )
                row_id = int(cur.lastrowid or 0)
        conn.commit()
    return row_id


def record_feedback(log_id: int, feedback: str) -> bool:
    """Attach user feedback (e.g., 'up' or 'down') to an existing call log."""
    p = _placeholder()
    with _get_connection() as conn:
        with closing(conn.cursor()) as cur:
            cur.execute(
                f"UPDATE llm_calls SET feedback = {p} WHERE id = {p}",
                (feedback, int(log_id)),
            )
            updated = cur.rowcount > 0
        conn.commit()
    return updated


def get_summary_stats() -> dict[str, Any]:
    """Aggregate global totals and per-team/agent/provider/model breakdowns."""
    with _get_connection() as conn:
        with closing(conn.cursor()) as cur:
            cur.execute(
                """
                SELECT
                    COUNT(*) AS total_calls,
                    COALESCE(SUM(total_tokens), 0) AS total_tokens,
                    COALESCE(SUM(estimated_cost_usd), 0.0) AS total_cost_usd,
                    COALESCE(AVG(latency_ms), 0.0) AS avg_latency_ms,
                    SUM(CASE WHEN status = 'error' THEN 1 ELSE 0 END) AS error_calls
                FROM llm_calls
                """
            )
            totals_row = dict(cur.fetchone() or {})

            cur.execute(
                """
                SELECT
                    team,
                    agent_name,
                    provider,
                    model,
                    COUNT(*) AS calls,
                    COALESCE(SUM(total_tokens), 0) AS total_tokens,
                    COALESCE(SUM(estimated_cost_usd), 0.0) AS total_cost_usd,
                    COALESCE(AVG(latency_ms), 0.0) AS avg_latency_ms,
                    SUM(CASE WHEN status = 'error' THEN 1 ELSE 0 END) AS errors
                FROM llm_calls
                GROUP BY team, agent_name, provider, model
                ORDER BY calls DESC
                """
            )
            breakdown = [dict(r) for r in cur.fetchall()]

    return {
        "backend": "postgresql" if USE_POSTGRES else "sqlite",
        "totals": {
            "total_calls": int(totals_row.get("total_calls") or 0),
            "total_tokens": int(totals_row.get("total_tokens") or 0),
            "total_cost_usd": round(float(totals_row.get("total_cost_usd") or 0.0), 6),
            "avg_latency_ms": round(float(totals_row.get("avg_latency_ms") or 0.0), 1),
            "error_calls": int(totals_row.get("error_calls") or 0),
        },
        "breakdown": breakdown,
    }


def get_recent_logs(limit: int = 25) -> list[dict[str, Any]]:
    """Return the most recent LLM call records ordered newest-first."""
    safe_limit = max(1, min(int(limit), 500))
    p = _placeholder()
    with _get_connection() as conn:
        with closing(conn.cursor()) as cur:
            cur.execute(
                f"""
                SELECT *
                FROM llm_calls
                ORDER BY id DESC
                LIMIT {p}
                """,
                (safe_limit,),
            )
            return [dict(r) for r in cur.fetchall()]