"""Director decision loop with a replaceable creative-generation provider.

The offline provider is a deterministic development fallback, not an LLM. A real
model adapter can implement CreativeProvider without changing memory or orchestration.
"""

from __future__ import annotations

from typing import Protocol
import inspect

from modules.director.memory import DirectorMemory
from modules.director.audience_intelligence import load_latest_audience_brief
from modules.director.models import CharacterBlueprint, EpisodePitch, SUPPORTED_GENRES
from modules.director.originality import audit_against_archive


class CreativeProvider(Protocol):
    def generate_pitch(
        self,
        genre: str,
        *,
        avoid_titles: set[str],
        existing_character_names: set[str],
        audience_context: str = "",
    ) -> EpisodePitch:
        """Generate one original pitch and any character blueprints it introduces."""


class GenrePolicy:
    """Prefer the least recently used genre to prevent creative repetition."""

    def choose(self, recent_genres: list[str]) -> str:
        counts = {genre: recent_genres.count(genre) for genre in SUPPORTED_GENRES}
        minimum = min(counts.values())
        return next(genre for genre in SUPPORTED_GENRES if counts[genre] == minimum)


class OfflineConceptProvider:
    """Small, transparent seed catalogue used for tests and offline smoke checks."""

    _IDEAS = {
        "horror": (
            ("கடைசி பேருந்து", "A passenger boards a bus that has no final stop.",
             "A night-shift nurse boards the last bus home and notices every passenger is describing a memory she has never told anyone.",
             "Meera", "A night-shift nurse with a sharp memory and quiet courage."),
            ("மூடிய அறை", "A locked room answers questions before they are asked.",
             "A new tenant discovers that the sealed room in her apartment predicts the next sentence spoken outside it.",
             "Nila", "A curious tenant who records strange sounds."),
        ),
        "mystery": (
            ("நாளைய கடிதம்", "A letter arrives one day before it is written.",
             "A small-town postmaster investigates letters that predict disappearances, only to find his own name on the next envelope.",
             "Arun", "A patient postmaster who notices tiny inconsistencies."),
            ("மறைந்த முகவரி", "A house appears on every map but has no physical address.",
             "A young surveyor traces a recurring address across old village maps and discovers that every resident remembers a different house there.",
             "Revathi", "A methodical surveyor who trusts maps more than rumours."),
            ("கடைசி பதிவு", "A library register records books that have not arrived yet.",
             "A temporary librarian investigates entries written in her handwriting for books that do not exist, each predicting a visitor's hidden secret.",
             "Saran", "A quiet librarian with a talent for noticing patterns."),
            ("மூன்றாவது சாட்சி", "Three witnesses remember the same incident in incompatible ways.",
             "A local reporter revisits a decades-old temple festival incident and finds that each witness remembers a different version of the same missing person.",
             "Janani", "A persistent reporter who listens carefully before drawing conclusions."),
            ("பெயரில்லா படம்", "An old photograph gains one unfamiliar person every year.",
             "A photo restorer tries to identify a stranger who slowly appears in a family's photographs, while the family insists nobody new has ever visited.",
             "Vikram", "A patient photo restorer with a sharp visual memory."),
        ),
        "comedy": (
            ("ஏலியன் மாமா", "An alien mistakes a village tea shop for a government office.",
             "A confused visitor from another planet tries to file a complaint about Earth's gravity at a village tea stall.",
             "Kuruvi", "An earnest alien who misunderstands human customs."),
        ),
        "fantasy": (
            ("நிழல் மரம்", "A tree lends people the shadow of someone they miss.",
             "A girl finds a tree whose borrowed shadows let people meet lost loved ones for exactly one minute.",
             "Thara", "A brave young illustrator who misses her grandmother."),
        ),
        "science_fiction": (
            ("மூன்று நிமிடங்கள்", "A phone receives calls from three minutes in the future.",
             "A repair technician uses impossible calls to prevent a chain of small accidents, until one call asks him not to answer.",
             "Kavin", "A practical phone repair technician with a curious mind."),
        ),
        "drama": (
            ("கடைசி குரல்", "An old voice note reconnects two estranged siblings.",
             "While clearing their childhood home, siblings discover a voice recording that changes what they believe about their father's final year.",
             "Anu", "An observant daughter who struggles to express grief."),
        ),
        "romance": (
            ("மழை நேர சந்திப்பு", "Two strangers keep meeting whenever it rains.",
             "A bus conductor and a street photographer discover that their repeated rainy-day meetings are connected to one forgotten act of kindness.",
             "Yazhini", "A street photographer who collects ordinary moments."),
        ),
        "adventure": (
            ("வரைபடம் இல்லாத பாதை", "A hand-drawn map changes every morning.",
             "Three cousins follow a shifting map through the hills to return an object to the person who hid it decades ago.",
             "Muthu", "A resourceful cousin who loves solving puzzles."),
        ),
    }

    def generate_pitch(
        self,
        genre: str,
        *,
        avoid_titles: set[str],
        existing_character_names: set[str],
        audience_context: str = "",
    ) -> EpisodePitch:
        if genre not in self._IDEAS:
            raise ValueError(f"No offline ideas configured for genre: {genre}")
        blocked = {title.casefold() for title in avoid_titles}
        for title, logline, premise, character_name, visual_identity in self._IDEAS[genre]:
            if title.casefold() in blocked:
                continue
            if character_name.casefold() in {name.casefold() for name in existing_character_names}:
                character_name = f"{character_name} புதியவர்"
            character = CharacterBlueprint(
                name=character_name,
                role="protagonist",
                visual_identity=visual_identity,
                personality=["curious", "determined"],
                voice_notes="Natural conversational Tamil; performance should fit the scene.",
            )
            return EpisodePitch(
                title=title,
                genre=genre,
                logline=logline,
                premise=premise,
                characters=[character],
            )
        raise RuntimeError(f"Offline concept catalogue is exhausted for genre: {genre}")


class DirectorCore:
    """Choose a genre, request a concept, and persist the creative decision."""

    def __init__(
        self,
        memory: DirectorMemory,
        provider: CreativeProvider,
        genre_policy: GenrePolicy | None = None,
        audience_database: str = "data/production.db",
    ) -> None:
        self.memory = memory
        self.provider = provider
        self.genre_policy = genre_policy or GenrePolicy()
        self.audience_database = audience_database

    def create_next_pitch(self) -> EpisodePitch:
        history = self.memory.recent_pitches(limit=len(SUPPORTED_GENRES) * 3)
        genre = self.genre_policy.choose([pitch.genre for pitch in history])
        pitch_arguments = {
            "avoid_titles": {item.title for item in history},
            "existing_character_names": self.memory.character_names(),
        }
        audience_context = load_latest_audience_brief(self.audience_database)
        # Preserve compatibility with third-party/test providers that implement
        # the original CreativeProvider signature without audience_context.
        parameters = inspect.signature(self.provider.generate_pitch).parameters
        if "audience_context" in parameters:
            pitch_arguments["audience_context"] = audience_context
        pitch = self.provider.generate_pitch(genre, **pitch_arguments)
        if pitch.genre != genre:
            raise ValueError("Creative provider returned a pitch in the wrong genre.")
        if self.memory.title_exists(pitch.title):
            raise ValueError(f"Creative provider repeated an existing title: {pitch.title}")
        archive = {
            item.episode_id: " ".join([item.title, item.logline, item.premise])
            for item in self.memory.recent_pitches(limit=10000)
        }
        candidate = " ".join([pitch.title, pitch.logline, pitch.premise])
        audit = audit_against_archive(candidate, archive)
        if not audit["passed"]:
            raise ValueError(
                "Potential internal story similarity detected against "
                f"{audit['similar_to']} (score={audit['highest_similarity']})."
            )
        self.memory.save_pitch(pitch)
        for character in pitch.characters:
            self.memory.save_character(character)
        return pitch
