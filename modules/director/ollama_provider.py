"""Local Ollama adapter for open-ended Tamil-first episode concepts.

Uses Python's standard library only. It calls a local Ollama server; no hosted
API, account, or per-request charge is involved.
"""
from __future__ import annotations

import json
from urllib.error import URLError
from urllib.request import Request, urlopen

from modules.director.models import CharacterBlueprint, EpisodePitch, SUPPORTED_GENRES
from modules.director.screenplay import DialogueLine, Screenplay, ScreenplayScene


class OllamaCreativeProvider:
    """Generate episode pitches with a locally running Ollama chat model."""

    def __init__(
        self,
        model: str = "qwen2.5:3b",
        base_url: str = "http://127.0.0.1:11434",
        timeout: int = 180,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _chat_json(self, system_prompt: str, user_prompt: str) -> dict:
        payload = {
            "model": self.model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.85},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        request = Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except URLError as exc:
            raise RuntimeError(
                "Could not reach local Ollama. Start Ollama and confirm the model "
                f"'{self.model}' is installed. Details: {exc}"
            ) from exc
        except (TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Ollama returned an invalid or timed-out response: {exc}") from exc

        content = result.get("message", {}).get("content")
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("Ollama returned an empty message.")
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Ollama did not return valid JSON for the requested schema.") from exc
        if not isinstance(parsed, dict):
            raise RuntimeError("Ollama JSON response must be an object.")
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

        system_prompt = (
            "You are an originality-first Tamil cinema writer inventing a wholly new fictional universe. "
            "Create from first principles. Never use an existing film, series, book, comic, game, "
            "folklore retelling, celebrity, creator, franchise, character, setting, dialogue, scene, "
            "signature costume, catchphrase, plot sequence, twist or distinctive visual identity as "
            "a template. Never create a sequel, reboot, crossover, parody, reskin or thinly disguised "
            "copy. Avoid recognisable combinations of traits even when names are changed. Use only "
            "broad genre conventions, not another work's specific expression. If an idea feels "
            "familiar, discard it and invent a substantially different one. Do not claim global "
            "copyright clearance. Invent the "
            "title, logline, premise, character names and character details in natural "
            "Tamil where appropriate. Do not imitate existing films, franchises, "
            "famous characters, or living creators. Return only valid JSON with keys "
            "title, logline, premise, characters. characters must be an array of "
            "objects with keys name, role, visual_identity, personality, voice_notes, "
            "backstory. Make the protagonist specific and memorable. Avoid generic "
            "plot twists and give the premise a clear dramatic engine."
        )
        user_prompt = (
            f"Genre: {genre}. Language: Tamil (ta). Format: short film/episode. "
            "Create one fresh concept suitable for a visually producible short. "
            f"Do not reuse these previous titles: {sorted(avoid_titles)}. "
            f"Do not reuse these character names: {sorted(existing_character_names)}. "
            "Keep the premise concrete, culturally grounded without relying on "
            "stereotypes, and give the protagonist a distinct motivation."
        )
        data = self._chat_json(system_prompt, user_prompt)
        try:
            raw_characters = data["characters"]
            if not isinstance(raw_characters, list) or not raw_characters:
                raise ValueError("characters must be a non-empty array")
            characters = [
                CharacterBlueprint(
                    name=item["name"],
                    role=item["role"],
                    visual_identity=item["visual_identity"],
                    personality=item.get("personality", []),
                    voice_notes=item.get("voice_notes", ""),
                    backstory=item.get("backstory", ""),
                )
                for item in raw_characters
            ]
            pitch = EpisodePitch(
                title=data["title"],
                genre=genre,
                logline=data["logline"],
                premise=data["premise"],
                characters=characters,
                language="ta",
                format="short",
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError(f"Ollama pitch did not match the Director schema: {exc}") from exc

        blocked_titles = {title.strip().casefold() for title in avoid_titles}
        blocked_names = {name.strip().casefold() for name in existing_character_names}
        if pitch.title.strip().casefold() in blocked_titles:
            raise RuntimeError("Ollama repeated a previous episode title; retry the concept.")
        if any(character.name.strip().casefold() in blocked_names for character in pitch.characters):
            raise RuntimeError("Ollama reused a character name from memory; retry the concept.")
        return pitch

    def generate_screenplay(
        self, episode: EpisodePitch, *, continuity_context: str = ""
    ) -> Screenplay:
        """Generate a complete Tamil screenplay using the same local Ollama model."""
        characters = [{
            "name": item.name, "role": item.role, "visual_identity": item.visual_identity,
            "personality": item.personality, "voice_notes": item.voice_notes,
            "backstory": item.backstory,
        } for item in episode.characters]
        system = (
            "You are an original Tamil screenwriter and visual storyteller. Write natural, "
            "speakable contemporary Tamil dialogue, not literal translations. Create a complete, "
            "producible short episode with a strong opening hook, escalating tension, distinct "
            "scene purposes, visual action, emotionally specific performances, a meaningful reveal "
            "and a satisfying ending with an earned next-episode question. Keep supplied characters' "
            "identities and motivations. Treat supplied continuity as binding canon. Do not imitate, "
            "quote, adapt or reskin existing works. Return JSON only with keys hook, scenes, ending, next_week_teaser. "
            "Each scene requires heading, visual_action, emotional_beat, camera_direction, "
            "sound_cues array, and dialogue array; each dialogue item requires character, text and "
            "delivery. Return at least five substantial scenes, one distinct story part for each weekday Short. Write dialogue in Tamil script."
        )
        user = json.dumps({
            "title": episode.title, "genre": episode.genre, "language": "Tamil",
            "logline": episode.logline, "premise": episode.premise,
            "characters": characters, "continuity_canon": continuity_context,
        }, ensure_ascii=False)
        data = self._chat_json(system, user)
        try:
            scenes = []
            for number, item in enumerate(data["scenes"], start=1):
                lines = [DialogueLine(
                    character=line["character"], text=line["text"],
                    delivery=line.get("delivery", "natural"),
                ) for line in item.get("dialogue", [])]
                scenes.append(ScreenplayScene(
                    number=number, heading=item["heading"],
                    visual_action=item["visual_action"],
                    emotional_beat=item["emotional_beat"],
                    camera_direction=item["camera_direction"],
                    sound_cues=item.get("sound_cues", []), dialogue=lines,
                ))
            screenplay = Screenplay(
                episode_id=episode.episode_id, title=episode.title,
                genre=episode.genre, language="ta", hook=data["hook"],
                scenes=scenes, ending=data["ending"], next_week_teaser=str(data.get("next_week_teaser") or ""),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError(f"Ollama screenplay did not match the Director schema: {exc}") from exc
        allowed = {item.name.casefold() for item in episode.characters}
        unknown = {
            line.character.casefold()
            for scene in screenplay.scenes for line in scene.dialogue
            if line.character.casefold() not in allowed
        }
        if unknown:
            raise RuntimeError(f"Ollama screenplay introduced unknown characters: {sorted(unknown)}")
        return screenplay
