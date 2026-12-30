import asyncio
import edge_tts
from pathlib import Path

VOICE = "ta-IN-PallaviNeural"

async def generate_voice(text, output_path):
    if not text or not text.strip():
        raise ValueError("Narration text cannot be empty.")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    communicate = edge_tts.Communicate(
        text=text,
        voice=VOICE,
        rate="-5%",
        pitch="+0Hz"
    )

    await communicate.save(str(output_path))

    if not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError("Voice generation failed.")

    return output_path


if __name__ == "__main__":
    print("Tamil voice engine: READY")
    print("Selected voice:", VOICE)
