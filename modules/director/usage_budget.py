"""Conservative local monthly spend guard and usage ledger for OpenAI text API calls.

This is an application-side estimate, not a billing statement. Requests reserve
their worst-case configured token cost atomically before network I/O, preventing
concurrent local processes from independently spending the same remaining budget.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


# USD per million text tokens (standard rates; cached-input savings are ignored).
MODEL_RATES = {
    "gpt-6.2-sol": (2.00, 10.00),
    "gpt-6.3-astra": (8.00, 40.00),
    "gpt-6.1-terra": (1.00, 5.00),
    "gpt-6-luna": (0.10, 0.50),
}


class UsageBudget:
    """Track usage and atomically reserve monthly budget before paid API calls."""

    def __init__(
        self,
        database: str | Path | None = None,
        monthly_budget_usd: float | None = None,
    ) -> None:
        self.database = Path(database or os.getenv(
            "OPENAI_USAGE_DATABASE", "data/openai_usage.sqlite3"
        ))
        self.monthly_budget_usd = float(
            monthly_budget_usd if monthly_budget_usd is not None
            else os.getenv("OPENAI_MONTHLY_BUDGET_USD", "5.00")
        )
        if self.monthly_budget_usd <= 0:
            raise ValueError("OPENAI_MONTHLY_BUDGET_USD must be greater than zero.")
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS api_usage (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    month TEXT NOT NULL,
                    model TEXT NOT NULL,
                    input_tokens INTEGER NOT NULL,
                    output_tokens INTEGER NOT NULL,
                    cost_usd REAL NOT NULL,
                    estimated INTEGER NOT NULL DEFAULT 0
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS api_usage_reservations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    month TEXT NOT NULL,
                    model TEXT NOT NULL,
                    reserved_cost_usd REAL NOT NULL,
                    status TEXT NOT NULL DEFAULT 'reserved'
                        CHECK(status IN ('reserved','settled')),
                    settled_at TEXT,
                    actual_cost_usd REAL
                )
            """)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database, timeout=30)
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    @staticmethod
    def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
        try:
            input_rate, output_rate = MODEL_RATES[model]
        except KeyError as exc:
            raise ValueError(
                f"No verified standard pricing configured for model {model!r}; "
                "refusing to make an unbudgeted request."
            ) from exc
        return (
            max(0, input_tokens) * input_rate
            + max(0, output_tokens) * output_rate
        ) / 1_000_000

    @staticmethod
    def _month(now: datetime | None = None) -> str:
        return (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m")

    def month_to_date_usd(self, now: datetime | None = None) -> float:
        month = self._month(now)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COALESCE(SUM(cost_usd), 0) FROM api_usage WHERE month = ?",
                (month,),
            ).fetchone()
        return float(row[0])

    def reserved_usd(self, now: datetime | None = None) -> float:
        month = self._month(now)
        with self._connect() as connection:
            row = connection.execute(
                """SELECT COALESCE(SUM(reserved_cost_usd), 0)
                   FROM api_usage_reservations WHERE month=? AND status='reserved'""",
                (month,),
            ).fetchone()
        return float(row[0])

    def ensure_within_budget(
        self, model: str, estimated_input_tokens: int, max_output_tokens: int
    ) -> float:
        projected = self.estimate_cost(model, estimated_input_tokens, max_output_tokens)
        spent = self.month_to_date_usd()
        reserved = self.reserved_usd()
        if spent + reserved + projected > self.monthly_budget_usd:
            raise RuntimeError(
                "OpenAI monthly budget guard blocked this request: "
                f"spent approximately ${spent:.4f}, held ${reserved:.4f}, "
                f"budget ${self.monthly_budget_usd:.2f}; "
                f"request reserve is ${projected:.4f}."
            )
        return projected

    def reserve_request(
        self, model: str, estimated_input_tokens: int, max_output_tokens: int
    ) -> int:
        """Atomically reserve worst-case request cost; unresolved requests stay held."""
        reserve = self.estimate_cost(model, estimated_input_tokens, max_output_tokens)
        now = datetime.now(timezone.utc)
        month = now.strftime("%Y-%m")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            spent = float(connection.execute(
                "SELECT COALESCE(SUM(cost_usd), 0) FROM api_usage WHERE month=?",
                (month,),
            ).fetchone()[0])
            held = float(connection.execute(
                """SELECT COALESCE(SUM(reserved_cost_usd), 0)
                   FROM api_usage_reservations WHERE month=? AND status='reserved'""",
                (month,),
            ).fetchone()[0])
            if spent + held + reserve > self.monthly_budget_usd:
                raise RuntimeError(
                    "OpenAI monthly budget guard blocked this request: "
                    f"spent approximately ${spent:.4f}, held ${held:.4f}, "
                    f"budget ${self.monthly_budget_usd:.2f}; "
                    f"request reserve is ${reserve:.4f}."
                )
            cursor = connection.execute(
                """INSERT INTO api_usage_reservations
                   (created_at, month, model, reserved_cost_usd, status)
                   VALUES (?, ?, ?, ?, 'reserved')""",
                (now.isoformat(), month, model, reserve),
            )
            return int(cursor.lastrowid)

    def settle_reservation(
        self, reservation_id: int, model: str, input_tokens: int, output_tokens: int,
        *, estimated: bool = False,
    ) -> float:
        """Replace a request's worst-case reserve with actual (or fallback) usage."""
        cost = self.estimate_cost(model, input_tokens, output_tokens)
        now = datetime.now(timezone.utc)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT model, status FROM api_usage_reservations WHERE id=?",
                (reservation_id,),
            ).fetchone()
            if row is None or row[0] != model or row[1] != "reserved":
                raise ValueError("OpenAI usage reservation is missing, mismatched, or already settled.")
            connection.execute(
                """INSERT INTO api_usage
                   (created_at, month, model, input_tokens, output_tokens, cost_usd, estimated)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (now.isoformat(), now.strftime("%Y-%m"), model,
                 max(0, input_tokens), max(0, output_tokens), cost, int(estimated)),
            )
            connection.execute(
                """UPDATE api_usage_reservations
                   SET status='settled', settled_at=?, actual_cost_usd=? WHERE id=?""",
                (now.isoformat(), cost, reservation_id),
            )
        return cost

    def record_usage(
        self, model: str, input_tokens: int, output_tokens: int, *, estimated: bool = False
    ) -> float:
        """Record externally observed usage (for tests or integrations without reservations)."""
        cost = self.estimate_cost(model, input_tokens, output_tokens)
        now = datetime.now(timezone.utc)
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO api_usage
                   (created_at, month, model, input_tokens, output_tokens, cost_usd, estimated)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (now.isoformat(), now.strftime("%Y-%m"), model,
                 max(0, input_tokens), max(0, output_tokens), cost, int(estimated)),
            )
        return cost
