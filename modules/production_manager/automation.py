"""Local-first scheduler with bounded retries, recovery and audit logging.

Only explicitly registered task handlers can run. No provider, billing or publishing
action is built in; production tasks must enforce their own approval gates.
"""
from __future__ import annotations
import json
import sqlite3
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

TaskHandler = Callable[[dict[str, Any]], Any]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


class AutomationScheduler:
    """SQLite-backed due-job runner; one claim at a time, handlers run outside DB locks."""
    def __init__(self, database: str | Path = "data/automation.db",
                 log_path: str | Path = "logs/automation.jsonl",
                 *, lease_seconds: int = 900) -> None:
        self.database, self.log_path = str(database), Path(log_path)
        self.lease_seconds = max(30, int(lease_seconds))
        if self.database != ":memory:":
            Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS jobs (
              id INTEGER PRIMARY KEY, job_key TEXT NOT NULL UNIQUE,
              task_name TEXT NOT NULL, payload_json TEXT NOT NULL,
              run_at TEXT NOT NULL, interval_seconds INTEGER,
              max_attempts INTEGER NOT NULL DEFAULT 3,
              attempts INTEGER NOT NULL DEFAULT 0,
              status TEXT NOT NULL DEFAULT 'scheduled',
              lease_token TEXT, lease_until TEXT,
              last_error TEXT NOT NULL DEFAULT '',
              created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS job_runs (
              id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL REFERENCES jobs(id),
              attempt INTEGER NOT NULL, started_at TEXT NOT NULL, finished_at TEXT,
              status TEXT NOT NULL, result_json TEXT, error TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_jobs_due ON jobs(status, run_at);
            CREATE INDEX IF NOT EXISTS idx_job_runs_job ON job_runs(job_id, id);
            """)
        self._recover_expired_leases()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=30000")
        return db

    def _log(self, event: dict[str, Any]) -> None:
        with self.log_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")

    def _recover_expired_leases(self) -> None:
        now = _stamp(_now())
        with self._connect() as db:
            rows = db.execute("SELECT id, attempts, max_attempts FROM jobs WHERE status='running' AND lease_until < ?", (now,)).fetchall()
            for row in rows:
                status = "failed" if row["attempts"] >= row["max_attempts"] else "scheduled"
                db.execute("UPDATE jobs SET status=?, run_at=?, lease_token=NULL, lease_until=NULL, last_error=?, updated_at=? WHERE id=?",
                    (status, now, "Recovered expired worker lease after interruption.", now, row["id"]))
                self._log({"event":"lease_recovered","job_id":row["id"],"status":status,"at":now})

    def schedule(self, job_key: str, task_name: str, *, run_at: datetime,
                 payload: dict[str, Any] | None = None, interval_seconds: int | None = None,
                 max_attempts: int = 3) -> int:
        if not job_key.strip() or not task_name.strip():
            raise ValueError("job_key and task_name are required.")
        if run_at.tzinfo is None:
            raise ValueError("run_at must include a timezone.")
        if interval_seconds is not None and interval_seconds < 1:
            raise ValueError("interval_seconds must be positive.")
        if max_attempts < 1 or max_attempts > 10:
            raise ValueError("max_attempts must be between 1 and 10.")
        now = _stamp(_now())
        with self._connect() as db:
            cur = db.execute("""INSERT INTO jobs(job_key,task_name,payload_json,run_at,interval_seconds,
                max_attempts,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)""",
                (job_key, task_name, json.dumps(payload or {}, ensure_ascii=False), _stamp(run_at),
                 interval_seconds, max_attempts, now, now))
            job_id = int(cur.lastrowid)
        self._log({"event":"job_scheduled","job_id":job_id,"job_key":job_key,"task":task_name,"run_at":_stamp(run_at)})
        return job_id

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM jobs ORDER BY run_at,id").fetchall()
        return [dict(row) | {"payload":json.loads(row["payload_json"])} for row in rows]

    def run_due(self, handlers: dict[str, TaskHandler], *, now: datetime | None = None,
                limit: int = 10) -> list[dict[str, Any]]:
        if limit < 1 or limit > 100:
            raise ValueError("limit must be between 1 and 100.")
        moment = now or _now()
        outcomes = []
        for _ in range(limit):
            token, started = uuid.uuid4().hex, _stamp(moment)
            with self._connect() as db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute("""SELECT * FROM jobs WHERE status='scheduled' AND run_at<=?
                    ORDER BY run_at,id LIMIT 1""", (started,)).fetchone()
                if row is None:
                    db.commit()
                    break
                handler = handlers.get(row["task_name"])
                if handler is None:
                    db.execute("UPDATE jobs SET status='failed',last_error=?,updated_at=? WHERE id=?",
                        ("No handler registered for task: " + row["task_name"], started, row["id"]))
                    db.commit()
                    self._log({"event":"job_rejected","job_id":row["id"],"reason":"unregistered_task"})
                    outcomes.append({"job_id":row["id"],"status":"failed","error":"unregistered task"})
                    continue
                attempt = row["attempts"] + 1
                lease_until = _stamp(moment + timedelta(seconds=self.lease_seconds))
                db.execute("""UPDATE jobs SET status='running',attempts=?,lease_token=?,lease_until=?,updated_at=?
                    WHERE id=? AND status='scheduled'""", (attempt,token,lease_until,started,row["id"]))
                run_id = db.execute("""INSERT INTO job_runs(job_id,attempt,started_at,status)
                    VALUES(?,?,?,'running')""", (row["id"],attempt,started)).lastrowid
                db.commit()
            self._log({"event":"job_started","job_id":row["id"],"attempt":attempt,"at":started})
            try:
                result = handler(json.loads(row["payload_json"]))
                result_json = json.dumps(result, ensure_ascii=False, default=str)
                finished = _stamp(_now())
                with self._connect() as db:
                    db.execute("UPDATE job_runs SET status='succeeded',finished_at=?,result_json=? WHERE id=?",
                        (finished,result_json,run_id))
                    if row["interval_seconds"]:
                        next_run = _stamp(moment + timedelta(seconds=row["interval_seconds"]))
                        db.execute("""UPDATE jobs SET status='scheduled',run_at=?,attempts=0,lease_token=NULL,
                            lease_until=NULL,last_error='',updated_at=? WHERE id=? AND lease_token=?""",
                            (next_run,finished,row["id"],token))
                        final_status = "scheduled"
                    else:
                        db.execute("""UPDATE jobs SET status='succeeded',lease_token=NULL,lease_until=NULL,
                            last_error='',updated_at=? WHERE id=? AND lease_token=?""", (finished,row["id"],token))
                        final_status = "succeeded"
                self._log({"event":"job_succeeded","job_id":row["id"],"attempt":attempt,"finished_at":finished})
                outcomes.append({"job_id":row["id"],"status":"succeeded","result":result})
            except Exception as exc:
                finished, message = _stamp(_now()), f"{type(exc).__name__}: {exc}"
                retry = attempt < row["max_attempts"]
                delay = min(3600, 30 * (2 ** (attempt - 1)))
                next_run = _stamp(moment + timedelta(seconds=delay))
                status = "scheduled" if retry else "failed"
                with self._connect() as db:
                    db.execute("UPDATE job_runs SET status='failed',finished_at=?,error=? WHERE id=?",
                        (finished,message,run_id))
                    db.execute("""UPDATE jobs SET status=?,run_at=?,lease_token=NULL,lease_until=NULL,
                        last_error=?,updated_at=? WHERE id=? AND lease_token=?""",
                        (status,next_run if retry else finished,message,finished,row["id"],token))
                self._log({"event":"job_failed","job_id":row["id"],"attempt":attempt,"retry":retry,
                    "retry_at":next_run if retry else None,"error":message,"traceback":traceback.format_exc(limit=4)})
                outcomes.append({"job_id":row["id"],"status":status,"error":message,"retry_at":next_run if retry else None})
        return outcomes

    def run_history(self, job_id: int) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM job_runs WHERE job_id=? ORDER BY id", (job_id,)).fetchall()
        return [dict(row) for row in rows]
