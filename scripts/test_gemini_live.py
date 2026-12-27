"""Smoke test for Gemini Live bidirectional audio WebSocket (BidiGenerateContent).

Reads GEMINI_API_KEY from .env (never hardcoded) and verifies that the live
model accepts a Spanish prompt and streams back 24 kHz PCM16 audio + transcript.
"""
import asyncio
import base64
import json
from pathlib import Path
import websockets


def load_env(path: Path = Path(".env")) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()
    return env


async def main() -> None:
    env = load_env()
    key = env.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("Missing GEMINI_API_KEY in .env")
    model = env.get("GEMINI_LIVE_MODEL", "models/gemini-2.5-flash-native-audio-latest")
    ws_url = (
        "wss://generativelanguage.googleapis.com/ws/"
        f"google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key={key}"
    )

    audio_bytes = 0
    transcript_chunks: list[str] = []
    audio_chunks = 0

    async with websockets.connect(ws_url, max_size=16 * 1024 * 1024) as ws:
        setup = {
            "setup": {
                "model": model,
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "speechConfig": {
                        "voiceConfig": {
                            "prebuiltVoiceConfig": {
                                "voiceName": env.get("GEMINI_VOICE_NAME", "Aoede")
                            }
                        }
                    },
                },
                "systemInstruction": {
                    "parts": [
                        {
                            "text": (
                                "Eres VoxIA, la asistente virtual de VoxTi Labs. "
                                "Responde en español chileno profesional, breve y cálido."
                            )
                        }
                    ]
                },
                "outputAudioTranscription": {},
            }
        }
        await ws.send(json.dumps(setup))
        setup_resp = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
        print("SETUP OK:", list(setup_resp.keys()))

        await ws.send(
            json.dumps(
                {
                    "clientContent": {
                        "turns": [
                            {
                                "role": "user",
                                "parts": [
                                    {
                                        "text": "Saluda brevemente en una frase como VoxIA de VoxTi Labs."
                                    }
                                ],
                            }
                        ],
                        "turnComplete": True,
                    }
                }
            )
        )

        while True:
            raw = await asyncio.wait_for(ws.recv(), timeout=20)
            msg = json.loads(raw)
            sc = msg.get("serverContent")
            if not sc:
                continue
            mt = sc.get("modelTurn", {})
            for part in mt.get("parts", []):
                inline = part.get("inlineData")
                if inline and inline.get("mimeType", "").startswith("audio/"):
                    data = base64.b64decode(inline["data"])
                    audio_bytes += len(data)
                    audio_chunks += 1
            ot = sc.get("outputTranscription")
            if ot and ot.get("text"):
                transcript_chunks.append(ot["text"])
            if sc.get("turnComplete"):
                break

    duration_sec = audio_bytes / (24000 * 2)
    print(f"LIVE OK! model={model}")
    print(f"  audio_chunks={audio_chunks}, bytes={audio_bytes}, duration={duration_sec:.2f}s (24kHz PCM16)")
    print(f"  transcript={''.join(transcript_chunks).strip()}")


if __name__ == "__main__":
    asyncio.run(main())
