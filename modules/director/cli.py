"""Command-line entry point for offline and local-model Director runs."""
from __future__ import annotations

import argparse
import json

from modules.director.api_provider import OpenAICompatibleProvider
from modules.director.core import DirectorCore, OfflineConceptProvider
from modules.director.memory import DirectorMemory
from modules.director.ollama_provider import OllamaCreativeProvider


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create a multi-genre episode concept with the AI Director."
    )
    parser.add_argument(
        "--database",
        default="data/director_memory.sqlite3",
        help="Local SQLite memory database path.",
    )
    parser.add_argument(
        "--provider",
        choices=("offline", "ollama", "api"),
        default="offline",
        help="offline is a fixed catalogue; ollama is local; api uses a configured hosted endpoint.",
    )
    parser.add_argument(
        "--model",
        default="qwen2.5:3b",
        help="Installed Ollama model name (used only with --provider ollama).",
    )
    parser.add_argument(
        "--ollama-url",
        default="http://127.0.0.1:11434",
        help="Local Ollama server base URL.",
    )
    args = parser.parse_args()

    memory = DirectorMemory(args.database)
    if args.provider == "ollama":
        provider = OllamaCreativeProvider(model=args.model, base_url=args.ollama_url)
        mode = f"LOCAL OLLAMA MODEL: {args.model}"
    else:
        provider = OfflineConceptProvider()
        mode = "OFFLINE DEVELOPMENT PROVIDER (not an LLM)"

    director = DirectorCore(memory, provider)
    pitch = director.create_next_pitch()

    print(f"DIRECTOR MODE: {mode}")
    print("NEW EPISODE CONCEPT")
    print(json.dumps(pitch.to_dict(), ensure_ascii=False, indent=2))
    print(f"Memory database: {args.database}")


if __name__ == "__main__":
    main()
