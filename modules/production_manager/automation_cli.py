"""CLI for local automation scheduling. It never publishes or spends provider credits."""
from __future__ import annotations
import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from modules.production_manager.automation import AutomationScheduler


def _handlers():
    def director_plan(payload):
        command=[sys.executable,"-m","modules.production_manager.director_cli",
                 "--provider",payload.get("provider","offline")]
        completed=subprocess.run(command,capture_output=True,text=True,timeout=1800)
        if completed.returncode:
            raise RuntimeError((completed.stderr or completed.stdout)[-3000:])
        return {"stdout":completed.stdout[-3000:],"returncode":completed.returncode}
    return {"director_plan":director_plan}


def main():
    parser=argparse.ArgumentParser(description="AI Director local automation scheduler")
    parser.add_argument("command",choices=("add-director-plan","list","run-due","daemon"))
    parser.add_argument("--job-key",default="daily-director-plan")
    parser.add_argument("--run-at",help="Timezone-aware ISO-8601 timestamp; defaults to now")
    parser.add_argument("--interval-seconds",type=int,default=86400)
    parser.add_argument("--database",default="data/automation.db")
    parser.add_argument("--log",default="logs/automation.jsonl")
    parser.add_argument("--poll-seconds",type=int,default=30)
    parser.add_argument("--provider",choices=("offline","ollama"),default="offline")
    args=parser.parse_args()
    scheduler=AutomationScheduler(args.database,args.log)
    if args.command=="add-director-plan":
        when=datetime.fromisoformat(args.run_at) if args.run_at else datetime.now(timezone.utc)
        job_id=scheduler.schedule(args.job_key,"director_plan",run_at=when,
            payload={"provider":args.provider},interval_seconds=args.interval_seconds)
        print(json.dumps({"job_id":job_id,"job_key":args.job_key,"next_run":when.isoformat()}))
    elif args.command=="list":
        print(json.dumps(scheduler.list_jobs(),ensure_ascii=False,indent=2))
    elif args.command=="run-due":
        print(json.dumps(scheduler.run_due(_handlers()),ensure_ascii=False,indent=2))
    else:
        if args.poll_seconds < 5: parser.error("--poll-seconds must be at least 5")
        print("Scheduler running. Ctrl+C to stop; only registered local tasks execute.")
        try:
            while True:
                outcomes=scheduler.run_due(_handlers())
                if outcomes: print(json.dumps(outcomes,ensure_ascii=False))
                time.sleep(args.poll_seconds)
        except KeyboardInterrupt:
            print("Scheduler stopped.")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
