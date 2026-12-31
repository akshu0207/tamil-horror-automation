from datetime import datetime, timedelta, timezone
import json
import pytest
from modules.production_manager.automation import AutomationScheduler


def clock():
 return datetime(2027,1,1,tzinfo=timezone.utc)


def test_job_runs_once_and_is_audited(tmp_path):
 s=AutomationScheduler(tmp_path/"jobs.db",tmp_path/"logs.jsonl")
 jid=s.schedule("plan-1","plan",run_at=clock(),payload={"episode":"pilot"})
 result=s.run_due({"plan":lambda p:{"ok":True,"episode":p["episode"]}},now=clock())
 assert result[0]["status"]=="succeeded"
 assert s.list_jobs()[0]["status"]=="succeeded"
 assert s.run_history(jid)[0]["status"]=="succeeded"
 assert json.loads((tmp_path/"logs.jsonl").read_text().splitlines()[-1])["event"]=="job_succeeded"


def test_future_job_is_not_run(tmp_path):
 s=AutomationScheduler(tmp_path/"jobs.db",tmp_path/"logs.jsonl")
 s.schedule("later","task",run_at=clock()+timedelta(days=1))
 assert s.run_due({"task":lambda p:None},now=clock())==[]


def test_unknown_task_fails_closed(tmp_path):
 s=AutomationScheduler(tmp_path/"jobs.db",tmp_path/"logs.jsonl")
 s.schedule("unknown","unregistered",run_at=clock())
 result=s.run_due({},now=clock())
 assert result[0]["status"]=="failed"
 assert "unregistered" in result[0]["error"]


def test_failed_task_gets_bounded_retry(tmp_path):
 s=AutomationScheduler(tmp_path/"jobs.db",tmp_path/"logs.jsonl")
 jid=s.schedule("retry","unstable",run_at=clock(),max_attempts=2)
 first=s.run_due({"unstable":lambda p:(_ for _ in ()).throw(RuntimeError("temporary"))},now=clock())
 assert first[0]["status"]=="scheduled"
 assert s.list_jobs()[0]["attempts"]==1
 assert len(s.run_history(jid))==1
 retry_at=datetime.fromisoformat(first[0]["retry_at"])
 second=s.run_due({"unstable":lambda p:(_ for _ in ()).throw(RuntimeError("again"))},now=retry_at)
 assert second[0]["status"]=="failed"
 assert s.list_jobs()[0]["attempts"]==2


def test_recurring_job_reschedules_after_success(tmp_path):
 s=AutomationScheduler(tmp_path/"jobs.db",tmp_path/"logs.jsonl")
 s.schedule("daily","task",run_at=clock(),interval_seconds=86400)
 result=s.run_due({"task":lambda p:"done"},now=clock())
 job=s.list_jobs()[0]
 assert result[0]["status"]=="succeeded"
 assert job["status"]=="scheduled" and job["attempts"]==0
 assert datetime.fromisoformat(job["run_at"]) > clock()


def test_handler_exception_does_not_stop_other_due_jobs(tmp_path):
 s=AutomationScheduler(tmp_path/"jobs.db",tmp_path/"logs.jsonl")
 s.schedule("bad","bad",run_at=clock(),max_attempts=1)
 s.schedule("good","good",run_at=clock())
 result=s.run_due({"bad":lambda p:1/0,"good":lambda p:"ok"},now=clock())
 assert [x["status"] for x in result]==["failed","succeeded"]


def test_schedule_requires_timezone_and_bounded_retry(tmp_path):
 s=AutomationScheduler(tmp_path/"jobs.db",tmp_path/"logs.jsonl")
 with pytest.raises(ValueError): s.schedule("naive","task",run_at=datetime(2027,1,1))
 with pytest.raises(ValueError): s.schedule("retry","task",run_at=clock(),max_attempts=11)
