import argparse
import json
import subprocess
from pathlib import Path

from modules.director.rights_gate import validate_production_assets

ROOT = Path(__file__).resolve().parents[2]


def resolve_path(value):
    if not value:
        return None
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def run_command(command):
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace"
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr[-4000:])
    return result


def build_audio(profile_path):
    profile_path = resolve_path(profile_path)

    with profile_path.open("r", encoding="utf-8-sig") as file:
        profile = json.load(file)

    narration = resolve_path(profile["narration"])
    output = resolve_path(profile["output"])
    music = resolve_path(profile.get("music"))
    cues = profile.get("sound_effects", [])

    if not narration or not narration.is_file():
        raise FileNotFoundError(f"Narration not found: {narration}")

    if music and not music.is_file():
        raise FileNotFoundError(f"Music not found: {music}")

    required_audio_paths = [narration]
    if music:
        required_audio_paths.append(music)

    for cue in cues:
        cue["resolved_path"] = resolve_path(cue["file"])
        if not cue["resolved_path"].is_file():
            raise FileNotFoundError(
                f"Sound effect not found: {cue['resolved_path']}"
            )
        required_audio_paths.append(cue["resolved_path"])
        if float(cue.get("start", 0)) < 0:
            raise ValueError("Sound effect start cannot be negative.")
        if float(cue.get("duration", 0)) <= 0:
            raise ValueError("Each sound effect needs a positive duration.")

    # Fail closed before invoking FFmpeg: every actual input stem must have
    # exactly one provenance/rights record in the profile's assets array.
    validate_production_assets(
        profile.get("assets"),
        required_audio_paths,
        base=ROOT,
    )

    output.parent.mkdir(parents=True, exist_ok=True)

    command = ["ffmpeg", "-y", "-i", str(narration)]
    input_index = 1
    music_index = None

    if music:
        music_index = input_index
        command.extend(["-stream_loop", "-1", "-i", str(music)])
        input_index += 1

    cue_indices = []
    for cue in cues:
        cue_indices.append(input_index)
        command.extend(["-i", str(cue["resolved_path"])])
        input_index += 1

    filters = []
    narration_volume = float(profile.get("narration_volume", 1.0))
    filters.append(
        f"[0:a]aresample=48000,volume={narration_volume}[voice]"
    )

    if music_index is not None:
        music_volume = float(profile.get("music_volume", 0.15))
        fade_start = float(profile.get("music_fade_start", 45))
        fade_duration = float(profile.get("music_fade_duration", 7))

        filters.append(
            f"[{music_index}:a]aresample=48000,"
            f"volume={music_volume},"
            f"afade=t=out:st={fade_start}:d={fade_duration}[music]"
        )
        filters.append(
            "[music][voice]sidechaincompress="
            "threshold=0.03:ratio=8:attack=25:release=600[ducked]"
        )
        filters.append(
            "[voice][ducked]amix=inputs=2:duration=first:"
            "dropout_transition=2[base]"
        )
    else:
        filters.append("[voice]anull[base]")

    current_label = "base"

    for position, (cue, index) in enumerate(zip(cues, cue_indices)):
        label = f"sfx{position}"
        next_label = f"mix{position}"

        delay_ms = round(float(cue.get("start", 0)) * 1000)
        source_start = float(cue.get("source_start", 0))
        duration = float(cue["duration"])
        volume = float(cue.get("volume", 0.7))

        filters.append(
            f"[{index}:a]aresample=48000,"
            f"atrim=start={source_start}:duration={duration},"
            f"asetpts=PTS-STARTPTS,volume={volume},"
            f"adelay=delays={delay_ms}:all=1[{label}]"
        )

        filters.append(
            f"[{current_label}][{label}]"
            f"amix=inputs=2:duration=first:"
            f"dropout_transition=0[{next_label}]"
        )
        current_label = next_label

    filters.append(
        f"[{current_label}]loudnorm=I=-16:TP=-1.5:LRA=11[out]"
    )

    command.extend([
        "-filter_complex", ";".join(filters),
        "-map", "[out]",
        "-c:a", "libmp3lame",
        "-b:a", "192k",
        "-ar", "48000",
        str(output)
    ])

    print("Narration:", narration)
    print("Music:", music if music else "Not configured")
    print("Sound effects:", len(cues))
    print("Output:", output)

    run_command(command)

    if not output.exists() or output.stat().st_size == 0:
        raise RuntimeError("Audio export failed.")

    print("\nAUDIO MIX COMPLETED")
    print("File size:", output.stat().st_size, "bytes")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--profile",
        default="config/audio_presets.json"
    )
    args = parser.parse_args()
    build_audio(args.profile)
