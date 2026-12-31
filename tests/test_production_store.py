from datetime import date

import pytest

from modules.production_manager.store import ProductionStore


@pytest.fixture
def store(tmp_path):
    return ProductionStore(tmp_path / "data" / "production.db")


def test_store_initializes_and_dashboard_is_empty(store):
    snapshot = store.dashboard_snapshot()
    assert snapshot["counts"]["episodes"] == 0
    assert snapshot["latest_budget"] is None
    assert snapshot["recent_events"] == []


def test_unverified_budget_is_rejected(store):
    with pytest.raises(ValueError, match="verified"):
        store.record_budget("2027-01", 66)


def test_verified_budget_is_persisted_and_upserted(store):
    budget_id = store.record_budget(
        "2027-01", 66, credits_expire_on=date(2027, 1, 31), verified=True
    )
    same_id = store.record_budget("2027-01", 80, verified=True, reserve_percent=20)
    assert same_id == budget_id
    assert store.dashboard_snapshot()["latest_budget"]["credits_granted"] == 80


def test_invalid_budget_values_are_rejected(store):
    with pytest.raises(ValueError):
        store.record_budget("Jan-2027", 10, verified=True)
    with pytest.raises(ValueError):
        store.record_budget("2027-01", -1, verified=True)


def test_episode_and_weekly_content_relationships_are_persisted(store):
    episode = store.create_episode("ep-001", "The House Woke")
    short = store.add_content_item(
        episode, "ep-001-short-01", "short", "The sound",
        source_footage_group="ep-001-footage",
    )
    compilation = store.add_content_item(
        episode, "ep-001-weekend", "compilation", "The full episode",
        source_footage_group="ep-001-footage",
    )
    assert short > 0 and compilation > 0
    assert store.dashboard_snapshot()["counts"]["content_items"] == 2


def test_content_requires_a_shared_footage_group(store):
    episode = store.create_episode("ep-002", "Episode")
    with pytest.raises(ValueError, match="source_footage_group"):
        store.add_content_item(episode, "short-1", "short", "Short", source_footage_group="")


def test_invalid_content_type_is_rejected(store):
    episode = store.create_episode("ep-003", "Episode")
    with pytest.raises(ValueError, match="content_type"):
        store.add_content_item(episode, "bad", "reel", "Bad", source_footage_group="group")


def test_shot_estimate_is_persisted(store):
    episode = store.create_episode("ep-004", "Episode")
    shot = store.add_shot(episode, "shot-01", "Slow push toward doorway", 30)
    assert shot > 0
    assert store.dashboard_snapshot()["counts"]["shots"] == 1


def test_generation_cannot_be_recorded_without_approval(store):
    episode = store.create_episode("ep-005", "Episode")
    store.add_shot(episode, "shot-05", "Aathirai hears a sound", 30)
    with pytest.raises(PermissionError, match="human approval"):
        store.record_generation("shot-05", provider="kling", credits_spent=30, status="completed")


def test_rejected_generation_approval_blocks_recording(store):
    episode = store.create_episode("ep-006", "Episode")
    store.add_shot(episode, "shot-06", "Door moves", 30)
    store.request_approval("generate", "shot-06")
    store.decide_approval("generate", "shot-06", approved=False)
    with pytest.raises(PermissionError):
        store.record_generation("shot-06", provider="kling", credits_spent=30, status="completed")


def test_approved_generation_is_recorded_and_audited(store):
    episode = store.create_episode("ep-007", "Episode")
    store.add_shot(episode, "shot-07", "Shadow crosses frame", 30)
    store.request_approval("generate", "shot-07")
    store.decide_approval("generate", "shot-07", approved=True, note="Approved by creator")
    generation = store.record_generation(
        "shot-07", provider="kling", credits_spent=30,
        status="completed", external_job_id="job-123", asset_path="assets/shot-07.mp4",
    )
    snapshot = store.dashboard_snapshot()
    assert generation > 0
    assert snapshot["counts"]["generations"] == 1
    assert any(event["event_type"] == "generation_recorded" for event in snapshot["recent_events"])


def test_missing_approval_request_cannot_be_decided(store):
    with pytest.raises(KeyError, match="No approval request"):
        store.decide_approval("publish", "ep-999", approved=True)


def test_footage_import_tracks_rights_status(store):
    episode = store.create_episode("ep-008", "Episode")
    asset = store.import_footage(
        episode, "asset-01", "assets/footage/scene.mp4", "video/mp4",
        rights_status="needs_review",
    )
    assert asset > 0
    assert store.dashboard_snapshot()["counts"]["footage_assets"] == 1


def test_data_survives_store_reopen(tmp_path):
    path = tmp_path / "persistent.db"
    first = ProductionStore(path)
    first.create_episode("ep-persist", "Persistence test")
    second = ProductionStore(path)
    assert second.dashboard_snapshot()["counts"]["episodes"] == 1


def test_foreign_keys_reject_unknown_episode(store):
    with pytest.raises(Exception):
        store.add_shot(999, "orphan-shot", "No parent episode", 0)
