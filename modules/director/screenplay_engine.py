"""Provider-driven screenplay expansion; no model or network is required."""

from __future__ import annotations

from typing import Protocol

from modules.director.continuity import ContinuityStore
from modules.director.models import EpisodePitch
from modules.director.screenplay import DialogueLine, Screenplay, ScreenplayScene
from modules.director.screenplay_validator import ScreenplayValidator


class ScreenplayProvider(Protocol):
    def generate_screenplay(
        self, episode: EpisodePitch, *, continuity_context: str = ""
    ) -> Screenplay:
        """Expand a pitch using the supplied approved fictional-world canon."""


class OfflineScreenplayProvider:
    """Deterministic structural fallback used for local development and tests.

    This is deliberately not presented as AI-generated writing. A creative model
    can replace it by implementing ScreenplayProvider.
    """

    def generate_screenplay(
        self, episode: EpisodePitch, *, continuity_context: str = ""
    ) -> Screenplay:
        # Offline output is a structural scaffold; it accepts canon context so
        # provider contracts remain consistent, but does not pretend to reason over it.
        lead = episode.characters[0]
        name = lead.name
        tamil = episode.language == "ta"

        if tamil:
            hook = f"{name} எதிர்பாராத ஒன்றைக் கவனிக்கிறார். ஆனால் அது ஏன் நடந்தது என்று அவருக்குத் தெரியவில்லை."
            scenes = [
                ScreenplayScene(
                    1, "உள். முக்கிய இடம் - இரவு",
                    f"{name} தனியாக இருக்கிறார். வழக்கமான சூழலில் ஒரு சிறிய, பொருந்தாத மாற்றம் தெரிகிறது.",
                    "ஆர்வத்துடன் கலந்த அமைதியின்மை.",
                    "சூழலை நிறுவும் அகலக் காட்சி; பின்னர் மாற்றத்தின் மீது மெதுவான நெருக்கக் காட்சி.",
                    ["மெதுவான சுற்றுப்புற ஒலி", "சிறிய ஒலி மாற்றம்"],
                    [DialogueLine(name, "இது... இப்போதுதான் நடந்ததா?", "கிசுகிசுப்பாக")],
                ),
                ScreenplayScene(
                    2, "உள். அதே இடம் - தொடர்ச்சி",
                    f"{name} அந்த மாற்றத்தை ஆராய்ந்து, {episode.premise} என்பதற்கான முதல் தடயத்தைக் கண்டுபிடிக்கிறார்.",
                    "சந்தேகம் உறுதியாக மாறுகிறது.",
                    "தடயத்தின் insert shot; கதாபாத்திரத்தின் முகபாவனைக்கு cut.",
                    ["தொலைவில் கேட்கும் மெல்லிய ஒலி", "இதயத் துடிப்பு போன்ற தாழ்ந்த தாளம்"],
                    [DialogueLine(name, "இதற்குப் பின்னால் ஏதோ காரணம் இருக்கிறது.", "கட்டுப்படுத்திய குரலில்")],
                ),
                ScreenplayScene(
                    3, "உள். மறைந்த உண்மை வெளிப்படும் இடம் - இரவு",
                    f"{name} முன்பு கவனிக்காத தொடர்புகளை இணைத்து, கதையின் மைய உண்மையை எதிர்கொள்கிறார்.",
                    "பயம், நிம்மதி அல்லது உணர்ச்சி — கதையின் வகைக்கு ஏற்ப வெளிப்படும் தருணம்.",
                    "மெதுவான tracking shot; உண்மை வெளிப்படும் தருணத்தில் நிலையான close-up.",
                    ["இசை மெதுவாக உயர்கிறது", "உண்மை வெளிப்படும் போது திடீர் அமைதி"],
                    [DialogueLine(name, "இப்போது எல்லாம் புரிகிறது.", "உணர்ச்சியுடன்")],
                ),
                ScreenplayScene(
                    4, "வெளி. இறுதி இடம் - விடியல்",
                    f"{name} எடுத்த முடிவின் விளைவை எதிர்கொள்கிறார். ஒரு சிறிய புதிய விவரம் அடுத்த கதைக்கான வாய்ப்பைத் திறக்கிறது.",
                    "முடிவின் உணர்ச்சியும் சிறிய எதிர்பார்ப்பும்.",
                    "முகபாவனையிலிருந்து மெதுவாக அகலக் காட்சிக்கு pull back.",
                    ["மென்மையான இறுதி இசை", "கடைசியில் ஒரு தனித்த ஒலி குறிப்பு"],
                    [DialogueLine(name, "இது முடிவு என்று நினைத்தேன்...", "மெதுவாக")],
                ),
                ScreenplayScene(
                    5, "உள். பழைய வீடு - நள்ளிரவு",
                    f"{name} வீட்டை விட்டு வெளியேறும்போது, முன்பு பார்த்த தடயம் மீண்டும் தோன்றுகிறது; அது இப்போது அவளைப் பின்தொடர்கிறது.",
                    "தற்காலிக நிம்மதி மீண்டும் அச்சமாக மாறுகிறது.",
                    "கதாபாத்திரத்தின் பின்னால் மெதுவாக நகரும் tracking shot; கடைசியில் இருளில் ஒரு silhouette.",
                    ["காற்றின் சத்தம் திடீரென நின்றுவிடுகிறது", "தொலைவில் மூன்று மெதுவான தட்டல்கள்"],
                    [DialogueLine(name, "நான் இதை முடிச்சுட்டேன்னு நினைச்சேன்...", "பதற்றமாக")],
                ),
            ]
            ending = "அவள் பார்த்த தடயம் அவளைத் தொடர்ந்து வந்திருப்பது தெரிய வருகிறது."
            next_week_teaser = "அடுத்த வாரம்: அந்தத் தடயம் யாருடையது, அது ஏன் ஆதிரையைத் தேர்ந்தெடுத்தது?"
        else:
            hook = f"{name} notices something that should not be there."
            scenes = [
                ScreenplayScene(1, "INT. PRIMARY LOCATION - NIGHT",
                    "The protagonist notices a small inconsistency in an otherwise familiar place.",
                    "Curiosity mixed with unease.", "Establishing wide shot, then a slow push-in.",
                    ["Low ambient room tone", "A subtle tonal shift"],
                    [DialogueLine(name, "Did that just happen?", "quietly")]),
                ScreenplayScene(2, "INT. SAME LOCATION - CONTINUOUS",
                    f"The protagonist investigates the first clue connected to: {episode.premise}",
                    "Suspicion becomes determination.", "Insert shot of the clue, then reaction close-up.",
                    ["Distant sound", "Low rhythmic pulse"],
                    [DialogueLine(name, "There is a reason this is happening.", "controlled")]),
                ScreenplayScene(3, "INT. REVELATION LOCATION - NIGHT",
                    "Previously disconnected details reveal the central truth.",
                    "The emotional turning point.", "Slow tracking shot into a held close-up.",
                    ["Music builds", "Sudden silence at the reveal"],
                    [DialogueLine(name, "Now I understand.", "emotional")]),
                ScreenplayScene(4, "EXT. FINAL LOCATION - DAWN",
                    "The protagonist faces the consequence; one final detail opens a new possibility.",
                    "Emotional resolution with a lingering question.", "Pull back from close-up to wide shot.",
                    ["Gentle closing score", "One distinct final sound"],
                    [DialogueLine(name, "I thought this was the end...", "softly")]),
                ScreenplayScene(5, "INT. OLD HOUSE - MIDNIGHT",
                    "As the protagonist leaves, the original clue appears again and seems to follow them.",
                    "Temporary relief turns into renewed dread.",
                    "A slow tracking shot behind the protagonist; a silhouette holds in the darkness.",
                    ["The wind abruptly stops", "Three distant knocks"],
                    [DialogueLine(name, "I thought this was over...", "uneasy")]),
            ]
            ending = "The clue has followed the protagonist beyond the original location."
            next_week_teaser = "Next week: who left the clue, and why did it choose the protagonist?"
        return Screenplay(
            episode_id=episode.episode_id, title=episode.title, genre=episode.genre,
            language=episode.language, hook=hook, scenes=scenes, ending=ending,
            next_week_teaser=next_week_teaser,
        )


class ScreenplayEngine:
    def __init__(
        self, provider: ScreenplayProvider, continuity_store: ContinuityStore | None = None
    ) -> None:
        self.provider = provider
        self.continuity_store = continuity_store

    def create(self, episode: EpisodePitch, *, world_id: str | None = None) -> Screenplay:
        """Create a screenplay, optionally grounding generation in a known world canon."""
        continuity_context = ""
        if world_id is not None:
            if self.continuity_store is None:
                raise ValueError("A ContinuityStore is required when world_id is supplied.")
            continuity_context = self.continuity_store.build_context(world_id)
        validator = ScreenplayValidator()
        feedback = ""
        last_errors: list[str] = []
        for attempt in range(2):
            screenplay = self.provider.generate_screenplay(
                episode,
                continuity_context=(continuity_context + feedback).strip(),
            )
            if screenplay.episode_id != episode.episode_id:
                raise ValueError("Screenplay belongs to a different episode.")
            report = validator.validate(
                episode,
                screenplay,
                continuity_store=self.continuity_store,
                world_id=world_id,
            )
            last_errors = [issue.message for issue in report.errors]
            if len(screenplay.scenes) < 5:
                last_errors.append(
                    f"Weekly release requires at least five scenes; found {len(screenplay.scenes)}."
                )
            if not screenplay.next_week_teaser.strip():
                last_errors.append("A Director-generated next_week_teaser is required for the serial release.")
            if report.is_valid and len(screenplay.scenes) >= 5 and screenplay.next_week_teaser.strip():
                return screenplay
            feedback = (
                "\n\nAUTOMATIC REWRITE REQUIRED. Do not ask for human approval. "
                "Fix every validation issue and return at least five distinct scenes "
                "for five sequential weekday Shorts. Issues: "
                + "; ".join(last_errors)
            )
        raise ValueError("Screenplay automatic rewrite failed: " + "; ".join(last_errors))
