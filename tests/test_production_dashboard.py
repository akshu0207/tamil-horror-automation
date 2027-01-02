from modules.production_manager.dashboard import DASHBOARD_HTML, build_dashboard_payload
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



def test_dashboard_exposes_google_flow_and_latest_director_episode(tmp_path):
    store = ProductionStore(tmp_path / "dashboard-flow.db")
    store.create_episode("aathirai-episode-001", "மறைந்த முகவரி", status="awaiting_assets")
    store.record_budget("2027-01", 26, verified=True)

    payload = build_dashboard_payload(store)

    assert payload["episodes"][0]["title"] == "மறைந்த முகவரி"
    assert payload["latest_budget"]["provider"] == "google_flow"
    assert "Creator Studio" in DASHBOARD_HTML
    assert "Your finished-video review desk" in DASHBOARD_HTML
    assert "Approve for publishing" in DASHBOARD_HTML
    assert "rights-evidence-" in DASHBOARD_HTML
    assert "Realistic altered or synthetic content disclosure" in DASHBOARD_HTML
    assert "Approve for publishing · upload privately" in DASHBOARD_HTML
    assert "Retry private upload" in DASHBOARD_HTML
    assert "Email notification centre" in DASHBOARD_HTML
    assert "Retry pending email alerts" in DASHBOARD_HTML
    assert "Important alerts only" in DASHBOARD_HTML
    assert "Channel intelligence" in DASHBOARD_HTML
    assert "Google Flow" in DASHBOARD_HTML
    assert "Kling" not in DASHBOARD_HTML
