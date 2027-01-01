"""Mocked integration coverage for the OpenAI-backed autonomous Director pipeline."""
import json
from types import SimpleNamespace
from unittest.mock import patch

from modules.director.asset_manager import AssetProductionManager
from modules.director.core import DirectorCore
from modules.director.memory import DirectorMemory
from modules.director.openai_responses_provider import OpenAIResponsesCreativeProvider
from modules.director.orchestrator import AutonomousProductionOrchestrator
from modules.director.screenplay_engine import ScreenplayEngine
from modules.director.usage_budget import UsageBudget
from modules.director.visual_asset_engine import VisualAssetEngine


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload, ensure_ascii=False).encode("utf-8")


def api_response(data):
    return {
        "status": "completed",
        "usage": {"input_tokens": 100, "output_tokens": 200},
        "output": [{
            "type": "message",
            "content": [{
                "type": "output_text",
                "text": json.dumps(data, ensure_ascii=False),
            }],
        }],
    }


def test_openai_provider_runs_through_autonomous_director_pipeline_without_network(tmp_path):
    pitch = {
        "title": "மூன்றாவது ஜன்னல்",
        "logline": "மூடப்பட்ட வீட்டில் ஒரு புதிய ஜன்னல் தோன்றுகிறது.",
        "premise": "ஒவ்வொரு இரவும் வீட்டின் சுவரில் தோன்றும் ஜன்னல், மறுநாள் நடக்கவிருக்கும் நிகழ்வைக் காட்டுகிறது.",
        "characters": [{
            "name": "மாலதி",
            "role": "protagonist",
            "visual_identity": "A young Tamil woman with a long braid and indigo cotton kurta.",
            "personality": ["curious", "determined"],
            "voice_notes": "Natural conversational Tamil with restrained emotion.",
            "backstory": "She returned to her grandmother's village after many years.",
        }],
    }
    screenplay = {
        "hook": "மாலதி வீட்டில் இல்லாத ஜன்னல் வழியாகத் தன்னையே பார்க்கிறாள்.",
        "ending": "ஜன்னல் மறைகிறது; ஆனால் அதன் கண்ணாடியில் அவளது பிரதிபலிப்பு மட்டும் நிற்கிறது.",
        "next_week_teaser": "அடுத்த வாரம்: கண்ணாடிக்குள் இருக்கும் மாலதி யார்?",
        "scenes": [
            {
                "heading": f"உள். பழைய வீடு - இரவு {number}",
                "visual_action": f"மாலதி சுவரில் தோன்றிய ஜன்னலை கவனிக்கிறாள்; காட்சி {number}.",
                "emotional_beat": f"ஆர்வம் மெதுவாக அச்சமாக மாறுகிறது; கட்டம் {number}.",
                "camera_direction": "மெதுவான push-in; முகபாவனையில் நிலையான close-up.",
                "sound_cues": ["தொலைவில் காற்றின் ஒலி", "மரத்தின் மெதுவான சத்தம்"],
                "dialogue": [{
                    "character": "மாலதி",
                    "text": f"இந்த ஜன்னல் இங்கே எப்படி வந்தது? {number}",
                    "delivery": "மெல்லிய, பதற்றமான குரலில்",
                }],
            }
            for number in range(1, 6)
        ],
    }
    fake_responses = [
        FakeResponse(api_response(pitch)),
        FakeResponse(api_response(screenplay)),
    ]
    budget = UsageBudget(tmp_path / "usage.sqlite3", monthly_budget_usd=5.0)
    provider = OpenAIResponsesCreativeProvider(
        api_key="test-key",
        model="gpt-6.2-sol",
        base_url="https://example.test/v1",
        usage_budget=budget,
        allow_paid_usage=True,
    )
    memory = DirectorMemory(tmp_path / "director.sqlite3")
    director = DirectorCore(memory, provider)
    screenplay_engine = ScreenplayEngine(provider)
    assets = AssetProductionManager(tmp_path / "assets.sqlite3")

    # Isolate orchestration wiring from subjective editorial scoring. All actual
    # structural screenplay validation, direction and blueprint stages still run.
    passing_review = SimpleNamespace(
        review=lambda episode, script: SimpleNamespace(
            passed=True, score=100, warnings=[], blockers=[]
        )
    )
    orchestrator = AutonomousProductionOrchestrator(
        director,
        screenplay_engine,
        review_engine=passing_review,
        asset_manager=assets,
        asset_base=str(tmp_path),
        visual_engine=VisualAssetEngine(asset_manager=assets),
        visual_output_directory=str(tmp_path / "visuals"),
    )

    with patch(
        "modules.director.openai_responses_provider.urlopen",
        side_effect=fake_responses,
    ) as mocked:
        result = orchestrator.run()

    assert mocked.call_count == 2
    assert result.episode is not None
    assert result.episode.title == "மூன்றாவது ஜன்னல்"
    assert result.screenplay is not None
    assert len(result.screenplay.scenes) == 5
    assert result.direction is not None
    assert result.blueprint is not None
    assert result.visual_report is not None
    assert result.visual_report.success
    assert result.status == "awaiting_assets"
    assert [stage.name for stage in result.stages] == [
        "character_universe_binding",
        "concept",
        "screenplay",
        "creative_studio",
        "narrative_review",
        "direction",
        "production_blueprint",
        "visual_asset_production",
        "asset_audit",
    ]
    # The local mocked usage ledger is exercised; no live API or paid media call occurs.
    assert budget.month_to_date_usd() > 0
    assert all(assets.get(key)["status"] == "placeholder" for key in result.visual_report.generated)
