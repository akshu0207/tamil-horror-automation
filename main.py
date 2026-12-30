import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def check_system():
    print("\n=== TAMIL HORROR AUTOMATION HEALTH CHECK ===")

    print(f"Python: {sys.version.split()[0]}")

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        print(f"FFmpeg: FOUND ({ffmpeg})")
    else:
        print("FFmpeg: NOT FOUND")

    settings = ROOT / "config" / "settings.json"

    if settings.exists():
        with settings.open(encoding="utf-8-sig") as file:
            config = json.load(file)
        print("Configuration: VALID")
        print(f"Channel: {config['channel']['name']}")
    else:
        print("Configuration: MISSING")

    required = [
        ROOT / "stories",
        ROOT / "assets",
        ROOT / "output",
        ROOT / "modules",
        ROOT / "tests"
    ]

    for folder in required:
        print(f"{folder.name}: {'FOUND' if folder.exists() else 'MISSING'}")

    print("\n=== CHECK COMPLETE ===")

if __name__ == "__main__":
    check_system()
