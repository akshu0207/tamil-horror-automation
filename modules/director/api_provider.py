"""Optional hosted OpenAI-compatible creative model adapter.

No provider is hardcoded. Configure an endpoint, model and API key through
environment variables. The adapter uses the Python standard library only.
"""
from __future__ import annotations

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from modules.director.models import CharacterBlueprint, EpisodePitch, SUPPORTED_GENRES
from modules.director.screenplay import DialogueLine, Screenplay, ScreenplayScene


class OpenAICompatibleProvider:
    """Generate pitches and screenplays through an OpenAI-compatible chat API."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout: int = 90,
    ) -> None:
        self.base_url = (base_url or os.getenv("DIRECTOR_API_BASE_URL", "")).rstrip("/")
        self.api_key = api_key if api_key is not None else os.getenv("DIRECTOR_API_KEY", "")
        self.model = model or os.getenv("DIRECTOR_MODEL", "")
        self.timeout = timeout
        if not self.base_url or not self.model:
            raise ValueError(
                "Set DIRECTOR_API_BASE_URL and DIRECTOR_MODEL before using this provider."
            )
        if not self.base_url.startswith(("https://", "http://")):
            raise ValueError("DIRECTOR_API_BASE_URL must be an HTTP(S) URL.")

    def _complete(self, system: str, user: str) -> dict:
        payload = {
            "model": self.model,
            "temperature": 0.85,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read(500).decode("utf-8", errors="replace")
            raise RuntimeError(f"Creative API returned HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Could not get a valid response from the creative API: {exc}") from exc
        try:
            content = result["choices"][0]["message"]["content"]
            parsed = json.loads(content)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError("Creative API response did not contain a valid JSON object.") from exc
        if not isinstance(parsed, dict):
            raise RuntimeError("Creative API JSON response must be an object.")
        return parsed

    def generate_pitch(
        self,
        genre: str,
        *,
        avoid_titles: set[str],
        existing_character_names: set[str],
    ) -> EpisodePitch:
        if genre not in SUPPORTED_GENRES:
            raise ValueError(f"Unsupported genre: {genre}")
        system = (
            "You are an originality-first Tamil screenwriter inventing a wholly new fictional universe. "
            "Create from first principles; do not use any existing film, series, book, comic, game, "
            "folklore retelling, celebrity, creator, franchise, character, setting, dialogue, scene, "
            "signature costume, catchphrase, plot sequence, twist, or distinctive visual identity as "
            "a template. Do not make a thinly disguised version, sequel, reboot, crossover, parody, "
            "or reskin of an existing work. Avoid recognisable combinations of traits even when names "
            "are changed. Use only broad genre conventions, not another work's specific expression. "
            "Invent original names, motivations, relationships, conflicts, locations, rules and outcomes. "
            "If an idea feels familiar or resembles a known work, discard it and invent a substantially "
            "different premise. Do not claim that you checked the whole world's media catalogue. "
            "Return only JSON with keys "
            "title, logline, premise, characters. Each character has name, role, "
            "visual_identity, personality (array), voice_notes and backstory. "
            "Write naturally in Tamil. Give the lead a distinct motivation and flaw."
        )
        user = (
            f"Genre: {genre}. Language: Tamil. Create one original short-film concept. "
            f"Avoid titles: {sorted(avoid_titles)}. Avoid character names: "
            f"{sorted(existing_character_names)}. Make it producible with a small cast "
            "and a limited number of locations. Avoid generic twists."
        )
        data = self._complete(system, user)
        try:
            raw = data["characters"]
            if not isinstance(raw, list) or not raw:
                raise ValueError("characters must be a non-empty array")
            characters = [CharacterBlueprint(
                name=item["name"], role=item["role"],
                visual_identity=item["visual_identity"],
                personality=item.get("personality", []),
                voice_notes=item.get("voice_notes", ""),
                backstory=item.get("backstory", ""),
            ) for item in raw]
            pitch = EpisodePitch(
                title=data["title"], genre=genre, logline=data["logline"],
                premise=data["premise"], characters=characters,
                language="ta", format="short",
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError(f"Creative API pitch did not match the Director schema: {exc}") from exc
        if pitch.title.strip().casefold() in {x.strip().casefold() for x in avoid_titles}:
            raise RuntimeError("Creative API repeated a previous episode title.")
        if any(c.name.strip().casefold() in {x.strip().casefold() for x in existing_character_names}
               for c in pitch.characters):
            raise RuntimeError("Creative API reused a character name from memory.")
        return pitch

    def generate_screenplay(
        self, episode: EpisodePitch, *, continuity_context: str = ""
    ) -> Screenplay:
        character_context = [
            {"name": c.name, "role": c.role, "personality": c.personality,
             "visual_identity": c.visual_identity, "voice_notes": c.voice_notes,
             "backstory": c.backstory}
            for c in episode.characters
        ]
        system = (
            "You are a professional screenwriter and film director. Expand the supplied "
            "episode into a complete, shootable short screenplay. Preserve character "
            "identity and motivation. Write dialogue in natural spoken Tamil. When "
            "approved fictional-world canon is supplied, treat it as binding truth: "
            "preserve character identities, relationships, world rules and canonical "
            "events; do not contradict or silently rewrite them. Use only canon facts "
            "relevant to this episode. Return "
            "JSON only: hook, scenes, ending, next_week_teaser. Each scene must contain heading, "
            "visual_action, emotional_beat, camera_direction, sound_cues (array), "
            "dialogue (array of objects with character, text, delivery). Include "
            "at least 5 substantial scenes, one distinct story part per weekday Short, escalating conflict, visual storytelling, "
            "distinct character reactions, a satisfying ending, and a compelling next-week teaser that follows naturally from the cliffhanger. All scenes, dialogue, "
            "shot ideas and sound cues must be newly invented for this episode. Do not recreate, "
            "quote, paraphrase, trace, or closely echo any existing scene or screenplay. Do not "
            "imitate a named director's or writer's signature style. Do not add metadata."
        )
        user = json.dumps({
            "title": episode.title, "genre": episode.genre, "language": episode.language,
            "logline": episode.logline, "premise": episode.premise,
            "characters": character_context,
            "approved_world_continuity_context": continuity_context,
        }, ensure_ascii=False)
        data = self._complete(system, user)
        try:
            scenes = []
            for number, item in enumerate(data["scenes"], start=1):
                dialogue = [DialogueLine(
                    character=line["character"], text=line["text"],
                    delivery=line.get("delivery", "natural"),
                ) for line in item.get("dialogue", [])]
                scenes.append(ScreenplayScene(
                    number=number, heading=item["heading"],
                    visual_action=item["visual_action"],
                    emotional_beat=item["emotional_beat"],
                    camera_direction=item["camera_direction"],
                    sound_cues=item.get("sound_cues", []), dialogue=dialogue,
                ))
            screenplay = Screenplay(
                episode_id=episode.episode_id, title=episode.title,
                genre=episode.genre, language=episode.language,
                hook=data["hook"], scenes=scenes, ending=data["ending"], next_week_teaser=str(data.get("next_week_teaser") or ""),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError(f"Creative API screenplay did not match the Director schema: {exc}") from exc
        allowed = {c.name.casefold() for c in episode.characters}
        unknown = {line.character.casefold() for scene in screenplay.scenes
                   for line in scene.dialogue if line.character.casefold() not in allowed}
        if unknown:
            raise RuntimeError(f"Screenplay introduced dialogue for unknown characters: {sorted(unknown)}")
        return screenplay
