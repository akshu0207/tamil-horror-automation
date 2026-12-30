import asyncio
import edge_tts

TEXT = """
வணககம. இத ஒர பயஙகரமன இரவ.
நன இநத வடடல தனயக இரககறன.
ஆனல என பனனல யர நறபத பல இரககறத.
"""

async def main():
    voice = edge_tts.Communicate(
        TEXT,
        voice="ta-IN-ValluvarNeural",
        rate="-5%"
    )
    await voice.save("assets/audio/valluvar_test.mp3")
    print("Test generated successfully.")

asyncio.run(main())
