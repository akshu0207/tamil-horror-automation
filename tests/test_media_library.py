from modules.production_manager.media_library import MediaLibrary
from modules.production_manager.store import ProductionStore


def test_register_media_records_hash_and_size_without_copying(tmp_path):
    source = tmp_path / "scene.mp4"
    source.write_bytes(b"sample video bytes")
    store = ProductionStore(tmp_path / "production.db")
    episode = store.create_episode("media-ep", "Media episode")
    result = MediaLibrary(store).register(
        episode_id=episode, asset_key="scene-01", source_path=source,
    )
    assert result["sha256"]
    assert result["file_size_bytes"] == len(b"sample video bytes")
    assert source.read_bytes() == b"sample video bytes"


def test_register_rejects_missing_file(tmp_path):
    store = ProductionStore(tmp_path / "production.db")
    episode = store.create_episode("missing-ep", "Missing media")
    try:
        MediaLibrary(store).register(
            episode_id=episode, asset_key="missing", source_path=tmp_path / "nope.mp4",
        )
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("Expected missing media to be rejected")


def test_register_rejects_unsupported_file_type(tmp_path):
    source = tmp_path / "payload.exe"
    source.write_bytes(b"not media")
    store = ProductionStore(tmp_path / "production.db")
    episode = store.create_episode("type-ep", "Type episode")
    try:
        MediaLibrary(store).register(
            episode_id=episode, asset_key="bad", source_path=source,
        )
    except ValueError as exc:
        assert "Unsupported" in str(exc)
    else:
        raise AssertionError("Expected unsupported media to be rejected")
