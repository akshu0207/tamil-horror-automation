"""Create evidence-neutral YouTube metadata drafts; never publish automatically."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass
from typing import Iterable


@dataclass(frozen=True)
class PublishingPack:
    format: str
    title: str
    description: str
    hashtags: tuple[str, ...]
    tags: tuple[str, ...]
    thumbnail_brief: str
    pinned_comment_draft: str
    notes: tuple[str, ...]

    def to_dict(self) -> dict:
        return asdict(self)


def _hashtag(value: str) -> str:
    normalized = "".join(
        char for char in value.strip().replace(" ", "")
        if unicodedata.category(char)[0] in {"L", "N", "M"}
    )
    return f"#{normalized}" if normalized else ""


def _clean_tags(values: Iterable[str], limit: int = 500) -> tuple[str, ...]:
    tags: list[str] = []
    used: set[str] = set()
    total = 0
    for raw in values:
        tag = re.sub(r"\s+", " ", str(raw)).strip(" ,#")
        key = tag.casefold()
        if not tag or key in used:
            continue
        cost = len(tag) + (1 if tags else 0)
        if total + cost > limit:
            continue
        tags.append(tag)
        used.add(key)
        total += cost
    return tuple(tags)


def build_publishing_pack(
    *,
    title: str,
    synopsis: str,
    series_name: str,
    content_format: str,
    keywords: Iterable[str] = (),
    character_names: Iterable[str] = (),
    episode_number: int | None = None,
    language: str = "ta",
    genre: str = "horror",
    call_to_action: str = "Subscribe for the next chapter.",
) -> PublishingPack:
    """Draft concise metadata from creator-supplied facts and keywords.

    Hashtags are relevance labels, not reach guarantees. No tags are invented
    from trending topics and no platform API is called.
    """
    if content_format not in {"short", "compilation"}:
        raise ValueError("content_format must be 'short' or 'compilation'.")
    if not title.strip() or not synopsis.strip() or not series_name.strip():
        raise ValueError("title, synopsis and series_name are required.")
    if episode_number is not None and episode_number < 1:
        raise ValueError("episode_number must be positive.")

    genre_labels = {
        "horror": "Horror", "mystery": "Mystery", "comedy": "Comedy",
        "fantasy": "Fantasy", "science_fiction": "Sci-Fi", "drama": "Drama",
        "romance": "Romance", "adventure": "Adventure",
    }
    genre_label = genre_labels.get(str(genre).strip().casefold())
    if not genre_label:
        raise ValueError(f"Unsupported genre for publishing metadata: {genre}")
    suffix = f" | Tamil {genre_label} Short" if content_format == "short" else f" | Tamil {genre_label} Story"
    numbered = f" EP {episode_number}" if episode_number is not None else ""
    title_core = title.strip()
    max_core_length = 100 - len(numbered) - len(suffix)
    if len(title_core) > max_core_length:
        if max_core_length >= 4:
            title_core = title_core[:max_core_length - 3].rstrip() + "..."
        else:
            title_core = title_core[:max_core_length]
    composed_title = f"{title_core}{numbered}{suffix}"

    unique_keywords = list(dict.fromkeys(
        str(item).strip() for item in keywords if str(item).strip()
    ))
    characters = list(dict.fromkeys(
        str(item).strip() for item in character_names if str(item).strip()
    ))
    hashtag_candidates = [series_name, f"Tamil{genre_label.replace('-', '')}", "TamilStory", *unique_keywords]
    hashtags: list[str] = []
    for item in hashtag_candidates:
        tag = _hashtag(item)
        if tag and tag.casefold() not in {value.casefold() for value in hashtags}:
            hashtags.append(tag)
        if len(hashtags) == 3:
            break

    tag_candidates = [series_name, f"Tamil {genre_label.casefold()}", f"Tamil {genre_label.casefold()} story", *unique_keywords, *characters]
    tags = _clean_tags(tag_candidates)
    character_line = f"Characters: {', '.join(characters)}.\n" if characters else ""
    description = (
        f"{series_name}\n\n{synopsis.strip()}\n\n{character_line}"
        f"{call_to_action.strip()}\n\n{' '.join(hashtags)}"
    ).strip()
    thumbnail_brief = (
        f"Create an original {content_format} thumbnail for '{title.strip()}'. "
        "Use one clear focal subject, readable contrast, a single strong emotion, "
        "and a visual clue from the supplied synopsis. Do not imitate an existing "
        "film poster, creator style, copyrighted character, or celebrity likeness."
    )
    pinned = (
        "What detail did you notice first? Share your theory below — "
        "please avoid spoilers for other viewers."
    )
    notes = (
        "Hashtags and tags are descriptive metadata, not a promise of reach.",
        "Use only keywords that genuinely describe this episode; do not add unrelated trending tags.",
        "Review Tamil spelling, title accuracy, thumbnail rights and platform policies before publishing.",
        "This is a draft only. No upload, schedule, comment or publishing action was performed.",
    )
    return PublishingPack(
        content_format, composed_title, description, tuple(hashtags), tags,
        thumbnail_brief, pinned, notes,
    )
