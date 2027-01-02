"""Native OpenAI Responses API adapter for the autonomous creative Director.

The adapter uses only the Python standard library. It never makes a request at
construction time; a request is sent only when the Director calls a generation
method. Paid usage is guarded by explicit CLI opt-in and a local monthly budget.
"""
from __future__ import annotations

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from modules.director.models import CharacterBlueprint, EpisodePitch, SUPPORTED_GENRES
from modules.director.screenplay import DialogueLine, Screenplay, ScreenplayScene
from modules.director.usage_budget import UsageBudget


def _character_schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "name": {"type": "string"}, "role": {"type": "string"},
            "visual_identity": {"type": "string"},
            "personality": {"type": "array", "items": {"type": "string"}},
            "voice_notes": {"type": "string"}, "backstory": {"type": "string"},
        },
        "required": ["name", "role", "visual_identity", "personality", "voice_notes", "backstory"],
        "additionalProperties": False,
    }


def _pitch_schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "title": {"type": "string"}, "logline": {"type": "string"},
            "premise": {"type": "string"},
            "characters": {"type": "array", "items": _character_schema()},
        },
        "required": ["title", "logline", "premise", "characters"],
        "additionalProperties": False,
    }


def _screenplay_schema() -> dict:
    dialogue = {
        "type": "object",
        "properties": {
            "character": {"type": "string"}, "text": {"type": "string"},
            "delivery": {"type": "string"},
        },
        "required": ["character", "text", "delivery"],
        "additionalProperties": False,
    }
    scene = {
        "type": "object",
        "properties": {
            "heading": {"type": "string"}, "visual_action": {"type": "string"},
            "emotional_beat": {"type": "string"}, "camera_direction": {"type": "string"},
            "sound_cues": {"type": "array", "items": {"type": "string"}},
            "dialogue": {"type": "array", "items": dialogue},
        },
        "required": ["heading", "visual_action", "emotional_beat", "camera_direction", "sound_cues", "dialogue"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "hook": {"type": "string"}, "scenes": {"type": "array", "items": scene},
            "ending": {"type": "string"}, "next_week_teaser": {"type": "string"},
        },
        "required": ["hook", "scenes", "ending", "next_week_teaser"],
        "additionalProperties": False,
    }


class OpenAIResponsesCreativeProvider:
    """Generate Tamil episode concepts and screenplays through /v1/responses."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        reasoning_effort: str | None = None,
        timeout: int = 180,
        max_output_tokens: int | None = None,
        usage_budget: UsageBudget | None = None,
        allow_paid_usage: bool | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else os.getenv("OPENAI_API_KEY", "")
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-6.2-sol")
        self.base_url = (base_url or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.reasoning_effort = reasoning_effort or os.getenv("OPENAI_REASONING_EFFORT", "medium")
        self.timeout = timeout
        self.max_output_tokens = int(
            max_output_tokens if max_output_tokens is not None
            else os.getenv("OPENAI_MAX_OUTPUT_TOKENS", "12000")
        )
        self.usage_budget = usage_budget or UsageBudget()
        self.allow_paid_usage = (
            os.getenv("OPENAI_ALLOW_PAID_USAGE", "").strip().lower() == "true"
            if allow_paid_usage is None else allow_paid_usage
        )
        if not self.api_key:
            raise ValueError("Set OPENAI_API_KEY before using the OpenAI creative provider.")
        if not self.base_url.startswith("https://"):
            raise ValueError("OPENAI_BASE_URL must use HTTPS.")
        if self.reasoning_effort not in {"low", "medium", "high"}:
            raise ValueError("OPENAI_REASONING_EFFORT must be low, medium, or high.")
        if not 1000 <= self.max_output_tokens <= 32000:
            raise ValueError("OPENAI_MAX_OUTPUT_TOKENS must be between 1000 and 32000.")

    def _generate_json(self, name: str, schema: dict, instructions: str, prompt: str) -> dict:
        if not self.allow_paid_usage:
            raise RuntimeError(
                "OpenAI paid usage is disabled. Set OPENAI_ALLOW_PAID_USAGE=true "
                "only after explicitly approving API spending."
            )
        payload = {
            "model": self.model,
            "reasoning": {"effort": self.reasoning_effort},
            "max_output_tokens": self.max_output_tokens,
            "input": [
                {"role": "system", "content": instructions + " Return only the requested structured JSON."},
                {"role": "user", "content": prompt},
            ],
            "text": {"format": {
                "type": "json_schema", "name": name, "strict": True, "schema": schema,
            }},
            "store": False,
        }
        encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        # UTF-8 byte count is intentionally used as a conservative token upper-bound
        # proxy for preflight budgeting; actual API usage is recorded after response.
        estimated_input_tokens = max(1, len(encoded))
        # Reserve the full configured worst-case cost atomically before network I/O.
        # If the request outcome is ambiguous (for example, a timeout), the reserve
        # remains held rather than risking an untracked charge over the monthly cap.
        reservation_id = self.usage_budget.reserve_request(
            self.model, estimated_input_tokens, self.max_output_tokens
        )
        request = Request(
            f"{self.base_url}/responses", data=encoded,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read(1200).decode("utf-8", errors="replace")
            raise RuntimeError(f"OpenAI Responses API returned HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Could not get a valid response from OpenAI Responses API: {exc}") from exc

        usage = result.get("usage") or {}
        input_tokens = usage.get("input_tokens")
        output_tokens = usage.get("output_tokens")
        estimated_usage = input_tokens is None or output_tokens is None
        if estimated_usage:
            input_tokens = estimated_input_tokens
            output_tokens = self.max_output_tokens
        self.usage_budget.settle_reservation(
            reservation_id, self.model, int(input_tokens), int(output_tokens),
            estimated=estimated_usage,
        )

        if result.get("status") != "completed":
            details = result.get("incomplete_details") or result.get("error") or result.get("status")
            raise RuntimeError(f"OpenAI response did not complete: {details}")
        fragments: list[str] = []
        for item in result.get("output", []):
            if item.get("type") != "message":
                continue
            for part in item.get("content", []):
                if part.get("type") == "refusal":
                    raise RuntimeError(f"OpenAI refused the creative request: {part.get('refusal', '')}")
                if part.get("type") == "output_text":
                    fragments.append(part.get("text", ""))
        raw = "".join(fragments).strip()
        if not raw:
            raise RuntimeError("OpenAI returned no structured output text.")
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError("OpenAI returned malformed JSON despite structured output mode.") from exc
        if not isinstance(parsed, dict):
            raise RuntimeError("OpenAI structured output must be a JSON object.")
        return parsed

    def generate_pitch(
        self, genre: str, *, avoid_titles: set[str], existing_character_names: set[str],
        audience_context: str = "",
    ) -> EpisodePitch:
        if genre not in SUPPORTED_GENRES:
            raise ValueError(f"Unsupported genre: {genre}")
        instructions = (
            "You are the lead creative writer of a premium Tamil multi-genre story studio. "
            "Invent a wholly original fictional premise from first principles. Do not adapt, imitate, "
            "reskin, quote, or closely echo existing films, series, books, games, folklore retellings, "
            "characters, scenes, dialogue, twists, or distinctive visual identities. Use broad genre "
            "conventions only. Write natural contemporary Tamil in Tamil script where appropriate. "
            "Prioritise a surprising but emotionally inevitable premise, a memorable protagonist with "
            "a want, a flaw and a personal stake, a clear dramatic engine, and a visual idea that can "
            "be filmed. Do not force horror tropes into non-horror genres. Create a small, producible cast. Never claim worldwide "
            "copyright clearance or originality verification."
        )
        prompt = (
            f"Genre: {genre}. Language: Tamil. Format: serial short-film episode. "
            f"Previously used titles to avoid: {sorted(avoid_titles)}. "
            f"Existing character names to avoid: {sorted(existing_character_names)}. "
            f"Aggregated audience evidence and guardrails (may be empty): {audience_context or 'No channel audience data yet; use independent creative judgement.'} "
            "Create one distinctive concept with a compelling Tamil title, logline, premise, and "
            "complete character blueprints. Make each character's visual identity specific enough "
            "for consistent cinematic 3D anime production. Include personality, voice notes and backstory."
        )
        data = self._generate_json("tamil_episode_pitch", _pitch_schema(), instructions, prompt)
        try:
            raw_characters = data["characters"]
            if not raw_characters:
                raise ValueError("characters must be a non-empty array")
            characters = [CharacterBlueprint(
                name=item["name"], role=item["role"], visual_identity=item["visual_identity"],
                personality=item["personality"], voice_notes=item["voice_notes"],
                backstory=item["backstory"],
            ) for item in raw_characters]
            pitch = EpisodePitch(
                title=data["title"], genre=genre, logline=data["logline"],
                premise=data["premise"], characters=characters, language="ta", format="short",
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError(f"OpenAI pitch did not match the Director schema: {exc}") from exc
        if pitch.title.strip().casefold() in {value.strip().casefold() for value in avoid_titles}:
            raise RuntimeError("OpenAI repeated a previous episode title.")
        blocked = {value.strip().casefold() for value in existing_character_names}
        if any(character.name.strip().casefold() in blocked for character in pitch.characters):
            raise RuntimeError("OpenAI reused a character name from Director memory.")
        return pitch

    def generate_screenplay(self, episode: EpisodePitch, *, continuity_context: str = "") -> Screenplay:
        characters = [{
            "name": item.name, "role": item.role, "visual_identity": item.visual_identity,
            "personality": item.personality, "voice_notes": item.voice_notes,
            "backstory": item.backstory,
        } for item in episode.characters]
        genre_direction = {
            "horror": "Build dread through cause and effect, atmosphere and earned scares; keep the emotional stakes human.",
            "mystery": "Plant fair clues, use honest misdirection, and make the central reveal surprising but logically satisfying.",
            "comedy": "Use character-led humour, precise setups and payoffs, escalating situations, and natural conversational timing.",
            "fantasy": "Create a vivid sense of wonder with consistent world rules, meaningful limits, and consequences for magic.",
            "science_fiction": "Make the speculative premise internally coherent and ground it in human choices and plausible consequences.",
            "drama": "Prioritise layered relationships, internal conflict, believable choices, and emotionally restrained turning points.",
            "romance": "Build chemistry through specific behaviour, vulnerability, mutual agency, and believable emotional obstacles.",
            "adventure": "Maintain forward momentum through discovery, escalating obstacles, resourceful decisions, and earned teamwork.",
        }[episode.genre]
        instructions = (
            "You are an award-winning Tamil screenwriter and genre-aware film director for a multi-genre studio. "
            "Write natural, speakable contemporary Tamil dialogue in Tamil script, with distinct "
            "voices, subtext, pauses and emotionally truthful reactions. Preserve every supplied "
            "character identity and all supplied continuity canon. Build a complete, filmable weekly "
            "episode with at least five substantial, distinct scenes, each capable of supporting one "
            "weekday Short. Match the tone, conflict, scene rhythm, reveals and ending to the selected "
            "genre; do not inject horror, suspense, romance, comedy or action tropes unless the genre "
            "and premise call for them. "
            f"Genre-specific direction: {genre_direction} "
            "Use visual storytelling, specific Tamil locations and lived-in details. Include a strong "
            "opening hook, a meaningful emotional payoff, a satisfying episode resolution and a natural "
            "next-week teaser consistent with the genre. Avoid filler, repetitive beats, exposition "
            "dumps and generic dialogue. All scenes and dialogue must be newly written; do not imitate "
            "or echo existing works."
        )
        prompt = json.dumps({
            "episode": {
                "title": episode.title, "genre": episode.genre, "language": "Tamil",
                "logline": episode.logline, "premise": episode.premise,
            },
            "character_canon": characters, "continuity_canon": continuity_context,
            "deliverable": (
                "Return a production-ready screenplay. For each scene provide heading, visual_action, "
                "emotional_beat, camera_direction, sound_cues and dialogue. Every dialogue line must "
                "name a supplied character and include spoken text plus delivery direction."
            ),
        }, ensure_ascii=False)
        data = self._generate_json("tamil_episode_screenplay", _screenplay_schema(), instructions, prompt)
        try:
            scenes = []
            for number, item in enumerate(data["scenes"], start=1):
                lines = [DialogueLine(
                    character=line["character"], text=line["text"], delivery=line["delivery"],
                ) for line in item["dialogue"]]
                scenes.append(ScreenplayScene(
                    number=number, heading=item["heading"], visual_action=item["visual_action"],
                    emotional_beat=item["emotional_beat"], camera_direction=item["camera_direction"],
                    sound_cues=item["sound_cues"], dialogue=lines,
                ))
            screenplay = Screenplay(
                episode_id=episode.episode_id, title=episode.title, genre=episode.genre,
                language="ta", hook=data["hook"], scenes=scenes,
                ending=data["ending"], next_week_teaser=data["next_week_teaser"],
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError(f"OpenAI screenplay did not match the Director schema: {exc}") from exc
        allowed = {item.name.casefold() for item in episode.characters}
        unknown = {
            line.character.casefold()
            for scene in screenplay.scenes for line in scene.dialogue
            if line.character.casefold() not in allowed
        }
        if unknown:
            raise RuntimeError(f"OpenAI screenplay introduced unknown characters: {sorted(unknown)}")
        if len(screenplay.scenes) < 5:
            raise RuntimeError("OpenAI screenplay must contain at least five substantial scenes.")
        return screenplay
