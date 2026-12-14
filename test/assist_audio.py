"""Replay speech through Home Assistant and retain the transcript, reply and audio."""
import argparse
import asyncio
import io
import json
import os
from pathlib import Path
import subprocess
from urllib.parse import urljoin, urlsplit
import wave

from aiohttp import ClientSession, ClientTimeout, WSMsgType


async def replay(base_url, token, input_file, output_dir, pipeline=None):
    pcm = await asyncio.to_thread(subprocess.check_output, [
        "ffmpeg", "-nostdin", "-v", "error", "-i", str(input_file),
        "-f", "s16le", "-ar", "16000", "-ac", "1", "pipe:1",
    ])
    request = {
        "id": 1, "type": "assist_pipeline/run", "start_stage": "stt",
        "end_stage": "tts", "input": {"sample_rate": 16000},
    }
    if pipeline:
        request["pipeline"] = pipeline
    result = {}
    audio_url = None
    async with ClientSession(timeout=ClientTimeout(total=90)) as client:
        async with asyncio.timeout(90), client.ws_connect(urljoin(base_url, "/api/websocket")) as ws:
            if (await ws.receive_json())["type"] != "auth_required":
                raise RuntimeError("Home Assistant did not request authentication")
            await ws.send_json({"type": "auth", "access_token": token})
            if (await ws.receive_json())["type"] != "auth_ok":
                raise RuntimeError("Home Assistant rejected authentication")
            await ws.send_json(request)
            async for message in ws:
                if message.type != WSMsgType.TEXT:
                    raise RuntimeError("Unexpected WebSocket response")
                payload = message.json()
                if payload.get("type") == "result" and not payload.get("success"):
                    raise RuntimeError(payload["error"]["message"])
                if payload.get("type") != "event":
                    continue
                event = payload["event"]
                data = event.get("data", {})
                match event["type"]:
                    case "run-start":
                        prefix = bytes([data["runner_data"]["stt_binary_handler_id"]])
                        for offset in range(0, len(pcm), 3200):
                            await ws.send_bytes(prefix + pcm[offset:offset + 3200])
                        await ws.send_bytes(prefix)
                    case "stt-end":
                        result["transcript"] = data["stt_output"]["text"]
                    case "tts-start":
                        result["reply"] = data["tts_input"]
                    case "tts-end":
                        audio_url = data["tts_output"]["url"]
                    case "error":
                        raise RuntimeError(f"{data['code']}: {data['message']}")
                    case "run-end":
                        break
        if not audio_url or not result.get("transcript") or not result.get("reply"):
            raise RuntimeError("Assist did not return a transcript, reply and audio")
        audio_url = urljoin(base_url, audio_url)
        base, target = urlsplit(base_url), urlsplit(audio_url)
        if (base.scheme, base.netloc) != (target.scheme, target.netloc):
            raise RuntimeError("Assist returned an audio URL on another origin")
        async with client.get(audio_url, headers={"Authorization": f"Bearer {token}"},
                              allow_redirects=False) as response:
            if response.status != 200:
                raise RuntimeError(f"Audio download returned HTTP {response.status}")
            audio = await response.read()
    decoded = await asyncio.to_thread(subprocess.check_output, [
        "ffmpeg", "-nostdin", "-v", "error", "-i", "pipe:0", "-f", "s16le",
        "-ar", "16000", "-ac", "1", "pipe:1",
    ], input=audio)
    if len(decoded) < 3200 or not any(decoded):
        raise RuntimeError("Assist returned empty or silent audio")
    await asyncio.to_thread(save_result, output_dir, result, decoded)
    return result


def save_result(output_dir, result, audio):
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "reply.wav").write_bytes(wav_bytes(audio))
    (output_dir / "result.json").write_text(json.dumps(result, indent=2) + "\n")


def wav_bytes(pcm, rate=16000):
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        audio.writeframes(pcm)
    return output.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--url", default="http://127.0.0.1:8123")
    parser.add_argument("--pipeline")
    args = parser.parse_args()
    result = asyncio.run(replay(args.url, os.environ["AGENT_RADIO_HA_TOKEN"],
                                args.input, args.output, args.pipeline))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
