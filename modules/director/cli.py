"""Command-line smoke test for the Director orchestration foundation."""

from __future__ import annotations

import argparse
import json

from modules.director.core import DirectorCore, OfflineConceptProvider
from modules.director.memory import DirectorMemory


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the offline development version of the autonomous Director."
    )
    parser.add_argument(
        "--database",
        default="data/director_memory.sqlite3",
        help="Local SQLite memory database path.",
    )
    args = parser.parse_args()

    memory = DirectorMemory(args.database)
    director = DirectorCore(memory, OfflineConceptProvider())
    pitch = director.create_next_pitch()

    print("DIRECTOR MODE: OFFLINE DEVELOPMENT PROVIDER (not an LLM)")
    print("NEW EPISODE CONCEPT")
    print(json.dumps(pitch.to_dict(), ensure_ascii=False, indent=2))
    print(f"Memory database: {args.database}")


if __name__ == "__main__":
    main()
