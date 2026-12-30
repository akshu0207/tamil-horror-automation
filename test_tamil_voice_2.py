import asyncio
import edge_tts
from pathlib import Path

TEXT = """
வணககம.

இத ஒர பயஙகரமன இரவ.

நன இநத வடடல தனயக இரககறன.

ஆனல...

எனககப பனனல யர நறபத பல இரககறத.

யர அத?

"""

async def main():
    output = Path("assets/audio/tamil_voice_test_2.mp3")

    communicate = edge_tts.Communicate(
        text=TEXT,
        voice="ta-IN-PallaviNeural",
        rate="-12%",
        pitch="+2Hz"
    )

    await communicate.save(str(output))
    print("Saved:", output.resolve())

asyncio.run(main())
