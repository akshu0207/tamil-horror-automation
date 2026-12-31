import pytest

from modules.director.continuity import (
    CanonicalCharacter,
    ContinuityEvent,
    ContinuityStore,
    Relationship,
    WorldProfile,
)


@pytest.fixture
def store(tmp_path):
    return ContinuityStore(tmp_path / "director.sqlite3")


@pytest.fixture
def world(store):
    item = WorldProfile(
        name="The Lantern Coast",
        premise="A coastal town where tides reveal forgotten paths.",
        rules=["A revealed path lasts until sunrise.", "No one can force the tide to reveal a path."],
        tone="mysterious and humane",
    )
    store.create_world(item)
    return item


def make_character(world, name="Aru", character_id="aru-1"):
    return CanonicalCharacter(
        character_id=character_id,
        world_id=world.world_id,
        name=name,
        role="path keeper",
        appearance="short silver hair, indigo coat, brass compass",
        personality=["patient", "observant"],
        voice_identity="low, warm Tamil voice with measured pacing",
        backstory="Raised near the old lighthouse.",
    )


def test_world_round_trip_and_listing(store, world):
    assert store.get_world(world.world_id) == world
    assert store.list_worlds() == [world]


def test_world_rejects_blank_rules():
    with pytest.raises(ValueError, match="empty entries"):
        WorldProfile("World", "Premise", [" "])


def test_character_registration_and_world_listing(store, world):
    character = make_character(world)
    store.register_character(character)
    assert store.get_character(character.character_id) == character
    assert store.characters_in_world(world.world_id) == [character]


def test_character_identity_cannot_be_silently_overwritten(store, world):
    character = make_character(world)
    store.register_character(character)
    changed = CanonicalCharacter(
        character_id=character.character_id,
        world_id=world.world_id,
        name=character.name,
        role=character.role,
        appearance="different appearance",
        personality=character.personality,
        voice_identity=character.voice_identity,
        backstory=character.backstory,
        created_at=character.created_at,
    )
    with pytest.raises(ValueError, match="immutable"):
        store.register_character(changed)


def test_character_requires_existing_world(store):
    character = CanonicalCharacter("id", "missing-world", "Aru", "lead", "blue coat")
    with pytest.raises(ValueError, match="world does not exist"):
        store.register_character(character)


def test_relationship_requires_characters_from_same_world(store, world):
    store.register_character(make_character(world))
    outsider_world = WorldProfile("Other", "Another place")
    store.create_world(outsider_world)
    store.register_character(make_character(outsider_world, "Mina", "mina-2"))
    relationship = Relationship(
        world_id=world.world_id,
        from_character_id="aru-1",
        to_character_id="mina-2",
        relationship_type="siblings",
    )
    with pytest.raises(ValueError, match="same world"):
        store.save_relationship(relationship)


def test_relationship_round_trip(store, world):
    store.register_character(make_character(world))
    store.register_character(make_character(world, "Mina", "mina-2"))
    relation = Relationship(world.world_id, "aru-1", "mina-2", "siblings", "Protective bond")
    store.save_relationship(relation)
    assert store.relationships_in_world(world.world_id) == [relation]


def test_relationship_rejects_self_reference(world):
    with pytest.raises(ValueError, match="itself"):
        Relationship(world.world_id, "aru-1", "aru-1", "friendship")


def test_noncanonical_events_are_not_returned_as_history(store, world):
    proposed = ContinuityEvent(
        world_id=world.world_id,
        event_type="injury",
        summary="Aru injures their hand.",
        episode_id="episode-1",
        character_ids=[],
        state_changes={"Aru": {"injury": "left hand"}},
        canonical=False,
    )
    store.record_event(proposed)
    assert store.canonical_events(world.world_id) == []


def test_canonical_events_are_returned_in_chronological_order(store, world):
    older = ContinuityEvent(world.world_id, "meeting", "Aru meets Mina.", "episode-1",
                            occurred_at="2026-01-01T00:00:00+00:00", canonical=True)
    newer = ContinuityEvent(world.world_id, "promise", "Mina makes a promise.", "episode-2",
                            occurred_at="2026-01-02T00:00:00+00:00", canonical=True)
    store.record_event(newer)
    store.record_event(older)
    assert store.canonical_events(world.world_id) == [older, newer]


def test_event_rejects_character_from_another_world(store, world):
    other = WorldProfile("Other", "A separate world")
    store.create_world(other)
    store.register_character(make_character(other, "Mina", "mina-2"))
    event = ContinuityEvent(world.world_id, "meeting", "They meet.", "episode-1",
                            character_ids=["mina-2"])
    with pytest.raises(ValueError, match="event world"):
        store.record_event(event)


def test_context_contains_only_canonical_events_and_continuity_rules(store, world):
    character = make_character(world)
    store.register_character(character)
    store.record_event(ContinuityEvent(
        world.world_id, "discovery", "Aru finds the hidden stair.", "episode-1",
        character_ids=[character.character_id], canonical=True,
    ))
    store.record_event(ContinuityEvent(
        world.world_id, "secret", "Aru reveals a secret.", "episode-2", canonical=False,
    ))
    context = store.build_context(world.world_id)
    assert "The Lantern Coast" in context
    assert "Aru" in context
    assert "Aru finds the hidden stair." in context
    assert "Aru reveals a secret." not in context
    assert "explicit canonical event" in context


def test_context_rejects_unknown_world(store):
    with pytest.raises(ValueError, match="World does not exist"):
        store.build_context("missing")


def test_event_limit_must_be_positive(store, world):
    with pytest.raises(ValueError, match="at least 1"):
        store.canonical_events(world.world_id, 0)
