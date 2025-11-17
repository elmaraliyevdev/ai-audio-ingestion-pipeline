import asyncio
import websockets
import httpx
import json
import numpy as np


async def listen_to_websocket(meeting_id):
    uri = f"ws://localhost:8000/ws/{meeting_id}"

    try:
        async with websockets.connect(uri) as websocket:
            print(f"Connected to meeting: {meeting_id}")

            while True:
                try:
                    message = await asyncio.wait_for(websocket.recv(), timeout=120.0)
                    data = json.loads(message)

                    if data["type"] == "transcription":
                        trans = data["data"]
                        # print(f"{trans['speaker_name']}: {trans['text']}")
                    elif data["type"] == "meeting_ended":
                        break

                except asyncio.TimeoutError:
                    break

    except websockets.exceptions.ConnectionClosed:
        print("Connection closed")
    except Exception as e:
        print(f"Error: {e}")


async def send_test_transcriptions(meeting_id):
    await asyncio.sleep(2)  # wait for websocket to connect

    async with httpx.AsyncClient(timeout=120.0) as client:
        print(f"Starting meeting: {meeting_id}")
        await client.post(f"http://localhost:8000/meetings/{meeting_id}/start")

        speakers = [
            ("speaker_001", "Alice", "Hello everyone!"),
            ("speaker_002", "Bob", "Hi Alice, how are you?"),
            ("speaker_001", "Alice", "I'm doing great, thanks!"),
        ]

        for idx, (speaker_id, name, _text) in enumerate(speakers):
            # generate random audio data (2 seconds)
            audio_data = (np.random.randn(32000) * 0.01 * 32767).astype(np.int16).tobytes()

            files = {'audio_file': ('audio.raw', audio_data, 'application/octet-stream')}
            data = {
                'meeting_id': meeting_id,
                'speaker_id': speaker_id,
                'speaker_name': name,
                'timestamp_ms': (idx + 1) * 2000,
                'duration_ms': 2000,
                'sample_rate': 16000
            }

            print(f"Sending audio from {name}")
            response = await client.post("http://localhost:8001/transcribe", files=files, data=data)
            print(f"Status: {response.status_code}")

            await asyncio.sleep(2)

        await asyncio.sleep(2)
        print(f"Ending meeting: {meeting_id}")
        await client.post(f"http://localhost:8000/meetings/{meeting_id}/end")

async def main():
    meeting_id = "websocket_test_meeting"
    await asyncio.gather(
        listen_to_websocket(meeting_id),
        send_test_transcriptions(meeting_id)
    )

if __name__ == "__main__":
    asyncio.run(main())
