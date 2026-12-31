import sqlite3\n\nimport pytest

from modules.video_engine.jobs import AnimationJobStore


def make_store(tmp_path):
    return AnimationJobStore(tmp_path / "jobs.sqlite3")


def test_job_is_persisted_and_retrievable_after_store_reopen(tmp_path):
    database = tmp_path / "jobs.sqlite3"
    store = AnimationJobStore(database)
    created = store.create_job(
        job_id="job-001", episode_id="pilot-001", provider="kling_manual",
        status="awaiting_manual_generation", artifact_path="output/kling/pilot.json",
        message="Manual generation required.", metadata={"credits_spent": 0},
    )

    reopened = AnimationJobStore(database)
    fetched = reopened.get_job("job-001")

    assert fetched == created
    assert fetched.status == "awaiting_manual_generation"
    assert fetched.metadata == {"credits_spent": 0}


def test_job_lifecycle_supports_approval_queue_and_completion(tmp_path):
    store = make_store(tmp_path)
    store.create_job(job_id="job-002", episode_id="ep-2", provider="local")
    assert store.transition("job-002", "awaiting_approval").status == "awaiting_approval"
    assert store.transition("job-002", "queued").status == "queued"
    assert store.transition("job-002", "running").status == "running"
    completed = store.transition(
        "job-002", "completed", artifact_path=tmp_path / "final.mp4",
        metadata_updates={"frames": 120}, message="Render completed.",
    )
    assert completed.status == "completed"
    assert completed.artifact_path == str(tmp_path / "final.mp4")
    assert completed.metadata == {"frames": 120}
    assert completed.message == "Render completed."


@pytest.mark.parametrize("status", ["failed", "cancelled"])
def test_manual_generation_job_can_finish_or_be_cancelled(tmp_path, status):
    store = make_store(tmp_path)
    store.create_job(
        job_id="manual-1", episode_id="ep-1", provider="kling_manual",
        status="awaiting_manual_generation",
    )
    assert store.transition("manual-1", status).status == status


def test_invalid_transition_is_rejected_without_mutating_job(tmp_path):
    store = make_store(tmp_path)
    store.create_job(job_id="job-003", episode_id="ep-3", provider="local")
    with pytest.raises(ValueError, match="Invalid animation job transition"):
        store.transition("job-003", "completed")
    assert store.get_job("job-003").status == "draft"


def test_terminal_jobs_cannot_be_reopened(tmp_path):
    store = make_store(tmp_path)
    store.create_job(job_id="job-004", episode_id="ep-4", provider="local")
    store.transition("job-004", "cancelled")
    with pytest.raises(ValueError, match="Invalid animation job transition"):
        store.transition("job-004", "queued")


def test_duplicate_job_ids_are_rejected(tmp_path):
    store = make_store(tmp_path)
    store.create_job(job_id="same", episode_id="ep", provider="local")
    with pytest.raises(sqlite3.IntegrityError):
        store.create_job(job_id="same", episode_id="ep", provider="local")


def test_list_jobs_filters_by_episode_and_validates_limit(tmp_path):
    store = make_store(tmp_path)
    store.create_job(job_id="a", episode_id="one", provider="local")
    store.create_job(job_id="b", episode_id="two", provider="local")
    assert [job.job_id for job in store.list_jobs(episode_id="one")] == ["a"]
    assert len(store.list_jobs(limit=1)) == 1
    with pytest.raises(ValueError, match="limit"):
        store.list_jobs(limit=0)


def test_create_rejects_invalid_identity_and_status(tmp_path):
    store = make_store(tmp_path)
    with pytest.raises(ValueError, match="episode_id"):
        store.create_job(job_id="id", episode_id=" ", provider="local")
    with pytest.raises(ValueError, match="Unsupported"):
        store.create_job(job_id="id", episode_id="ep", provider="local", status="teleport")
