from modules.production_manager.dashboard import build_dashboard_payload
from modules.production_manager.store import ProductionStore


def test_dashboard_payload_exposes_persisted_counts_and_budget(tmp_path):
    store = ProductionStore(tmp_path / "dashboard.db")
    store.create_episode("dashboard-ep", "Dashboard episode")
    store.record_budget("2027-01", 66, verified=True)
    payload = build_dashboard_payload(store)
    assert payload["counts"]["episodes"] == 1
    assert payload["latest_budget"]["credits_granted"] == 66


def test_dashboard_payload_is_json_serializable(tmp_path):
    import json

    payload = build_dashboard_payload(ProductionStore(tmp_path / "dashboard.db"))
    assert json.loads(json.dumps(payload))["counts"]["shots"] == 0
