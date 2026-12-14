"""Verify ESPHome input, playback, and completion delivery through hassmic-host."""
import asyncio
import base64
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import tempfile
import uuid

from homeassistant.components.assist_pipeline.pipeline import KEY_ASSIST_PIPELINE
from homeassistant.components.assist_pipeline.const import WAKE_WORD_COOLDOWN
from homeassistant.helpers import entity_registry

from assist_audio import wav_bytes

ROOT = Path(__file__).resolve().parents[1]
GUEST_PORT = 19034
HOST_PORT = 19035
MEDIA_PORT = 18765


class VirtualEcho:
    def __init__(self, instance, binary, http_port):
        self.instance = instance
        self.binary = binary
        self.http_port = http_port
        self.key = base64.b64encode(secrets.token_bytes(32)).decode()

    async def __aenter__(self):
        source = await asyncio.to_thread(Path(__file__).with_name("virtual_echo_guest.py").read_text)
        self.command = [
            "ssh", "-F", str(Path.home() / ".lima" / self.instance / "ssh.config"),
            "-o", "ControlMaster=no", "-o", "ControlPath=none",
            "-o", "ExitOnForwardFailure=yes",
            "-L", f"127.0.0.1:{HOST_PORT}:127.0.0.1:{GUEST_PORT}",
            "-R", f"127.0.0.1:{MEDIA_PORT}:127.0.0.1:{self.http_port}", f"lima-{self.instance}",
            shlex.join(["python3", "-u", "-c", source, self.binary, str(GUEST_PORT), self.key]),
        ]
        self.process = await asyncio.create_subprocess_exec(
            *self.command, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            limit=1024 * 1024,
        )
        try:
            await eventually(self.listening, 12)
        except BaseException:
            await self.__aexit__(None, None, None)
            raise
        return self

    async def __aexit__(self, *_):
        self.process.stdin.close()
        try:
            await asyncio.wait_for(self.process.wait(), 10)
        except TimeoutError:
            self.process.terminate()
            await self.process.wait()

    @staticmethod
    async def listening():
        try:
            _, writer = await asyncio.open_connection("127.0.0.1", HOST_PORT)
        except OSError:
            return False
        writer.close()
        await writer.wait_closed()
        # SSH opens its local listener before the daemon has started in the guest.
        await asyncio.sleep(0.8)
        return True

    async def call(self, action, **data):
        self.process.stdin.write(json.dumps(dict(action=action, **data)).encode() + b"\n")
        await self.process.stdin.drain()
        async with asyncio.timeout(10):
            line = await self.process.stdout.readline()
        if not line:
            raise RuntimeError("Virtual Echo fixture stopped")
        return json.loads(line)


async def eventually(check, timeout=20):
    async with asyncio.timeout(timeout):
        while not (result := await check()):
            await asyncio.sleep(0.15)
        return result


async def command(*args, env=None, success=True, cwd=ROOT):
    process = await asyncio.create_subprocess_exec(
        *args, env=env, cwd=cwd, stdin=asyncio.subprocess.DEVNULL
    )
    try:
        status = await asyncio.wait_for(process.wait(), 60)
    except TimeoutError:
        process.kill()
        await process.wait()
        raise
    if (status == 0) != success:
        raise RuntimeError(f"{args[0]} exited with {status}")


async def verify_echo(hass, echo, pipeline, entry, recording, output, base_url, token, desktop_reply=None):
    registry = entity_registry.async_get(hass)

    async def registered_satellite():
        return next((e.entity_id for e in entity_registry.async_entries_for_config_entry(
            registry, entry.entry_id) if e.domain == "assist_satellite"), None)

    satellite = await eventually(registered_satellite)
    debug = hass.data[KEY_ASSIST_PIPELINE].pipeline_debug

    async def state_is(value):
        return (state := hass.states.get(satellite)) and state.state == value

    async def new_trace(before):
        for run_id, run in debug.get(pipeline, {}).items():
            if run_id not in before:
                return run
        return None

    async def audio_since(size):
        return await echo.call("size") > size + 4000

    await eventually(lambda: state_is("idle"))
    start = await echo.call("size")
    await echo.call("button")
    await eventually(lambda: state_is("listening"))
    await echo.call("button")
    await eventually(lambda: state_is("idle"))
    if await echo.call("size") != start:
        raise RuntimeError("Cancelled run wrote audio")
    print("PASS virtual Echo button starts and cancels listening", flush=True)
    await asyncio.sleep(WAKE_WORD_COOLDOWN)

    cases = [
        ("button", "button", recording, "syntax check passed"),
        ("wake", "wake", recording, "syntax check passed"),
    ]
    recall = output / "recall.aiff"
    if recall.exists():
        cases.append(("recall", "button", recall, "blue bicycle"))
    desktop = output / "desktop.aiff"
    if desktop_reply:
        cases.append(("desktop", "button", desktop, desktop_reply))
    for name, action, fixture, expected in cases:
        pcm = await asyncio.to_thread(subprocess.check_output, [
            "ffmpeg", "-nostdin", "-v", "error", "-i", str(fixture),
            "-af", "adelay=500:all=1,apad=pad_dur=1.6",
            "-f", "s16le", "-ar", "16000", "-ac", "1", "pipe:1",
        ])
        before = set(debug.get(pipeline, {}))
        start = await echo.call("size")
        await echo.call("feed", pcm=base64.b64encode(pcm).decode())
        await echo.call(action)
        trace = await eventually(lambda: new_trace(before))

        async def run_ended():
            return any(event.type.value in ("run-end", "error") for event in trace.events)

        await eventually(run_ended, 44 if name == "desktop" else 20)
        await echo.call("feed", pcm="")
        stages = {event.type.value: event.data for event in trace.events}
        if "error" in stages:
            raise RuntimeError(f"Virtual Echo {name} pipeline error: {stages['error']!r}")
        transcript = stages["stt-end"]["stt_output"]["text"]
        reply = stages["tts-start"]["tts_input"]
        if "agentradio" not in transcript.casefold().replace(" ", "") or expected not in reply.casefold():
            raise RuntimeError(f"{name}: {transcript!r} -> {reply!r}")
        await eventually(lambda: audio_since(start))
        await eventually(lambda: state_is("idle"))
        pcm_reply = base64.b64decode(await echo.call("read", offset=start))
        if not any(pcm_reply):
            raise RuntimeError("Virtual Echo playback was silent")
        await asyncio.to_thread((output / f"echo-{name}.wav").write_bytes,
                                wav_bytes(pcm_reply, rate=48000))
        print(f"PASS virtual Echo {name}: {transcript!r} -> {reply!r}, {len(pcm_reply)} playback bytes",
              flush=True)
        await asyncio.sleep(WAKE_WORD_COOLDOWN)

    await verify_notifications(hass, echo, satellite, base_url, token, output)


async def verify_notifications(hass, echo, satellite, base_url, token, output):
    notifier = str(ROOT / "agent-radio")

    async def played_since(offset):
        async def finished():
            size = await echo.call("size")
            state = hass.states.get(satellite)
            return size if state and state.state == "idle" and size > offset + 4000 else None

        await eventually(finished)
        return base64.b64decode(await echo.call("read", offset=offset))

    with tempfile.TemporaryDirectory(prefix="agent-radio-notify-") as directory:
        env = dict(os.environ, AGENT_RADIO_STATE_DIR=directory, AGENT_RADIO_HA_URL=base_url,
                   AGENT_RADIO_HA_TOKEN=token, AGENT_RADIO_HA_SATELLITE=satellite)
        receipt = Path(directory) / "receipt.json"
        writer = "File.write(ARGV.fetch(0), ARGV.fetch(1))"
        hook = json.dumps([notifier, "notify", "/usr/bin/ruby", "-e", writer, str(receipt)])
        before = await echo.call("size")
        await command("codex", "exec", "--ignore-user-config", "--skip-git-repo-check",
                      "--sandbox", "read-only", "-c", f"notify={hook}",
                      "Reply only Agent Radio ready. Use no tools.", env=env, cwd=directory)
        event = receipt.read_text()
        original = json.loads(event)
        if original["type"] != "agent-turn-complete":
            raise RuntimeError("Unexpected forwarded Codex event")
        playback = await played_since(before)
        if len(playback) < 4000 or not any(playback):
            raise RuntimeError("Real Codex turn did not produce satellite audio")
        await asyncio.to_thread((output / "echo-completion.wav").write_bytes,
                                wav_bytes(playback, rate=48000))
        after = await echo.call("size")
        await asyncio.gather(*(command(notifier, "notify", event, env=env) for _ in range(3)))
        await asyncio.sleep(0.5)
        if await echo.call("size") != after:
            raise RuntimeError("Repeated event produced more playback")
        print(f"PASS real Codex completion and original notifier forwarding; replay silent ({len(playback)} bytes)",
              flush=True)

        async def fresh(**options):
            payload = json.dumps(dict(original, **{"turn-id": uuid.uuid4().hex}))
            await command(notifier, "notify", payload, env=options.get("env", env),
                          success=options.get("success", True))
            return payload

        await command(notifier, "mute", env=env)
        muted_event = await fresh()
        await command(notifier, "unmute", env=env)
        await command(notifier, "notify", muted_event, env=env)
        start = datetime.now() - timedelta(minutes=5)
        end = start + timedelta(minutes=10)
        await command(notifier, "quiet", start.strftime("%H:%M"), end.strftime("%H:%M"), env=env)
        await fresh()
        await command(notifier, "quiet", "off", env=env)
        if await echo.call("size") != after:
            raise RuntimeError("Muted turn, replay after unmute, or quiet turn produced audio")
        await fresh()
        unmuted = await played_since(after)
        if len(unmuted) != len(playback):
            raise RuntimeError("A fresh unmuted turn did not produce one full cue")
        after = await echo.call("size")
        print("PASS satellite mute, unmute, quiet hours and suppression after unmute", flush=True)

        entry_id = entity_registry.async_get(hass).async_get(satellite).config_entry_id
        if not await hass.config_entries.async_unload(entry_id):
            raise RuntimeError("Could not unload the virtual satellite")
        unavailable = await fresh(success=False)
        await command(notifier, "notify", unavailable, env=env)
        if await echo.call("size") != after:
            raise RuntimeError("Unavailable satellite attempt produced audio")
        print("PASS unavailable satellite returns failure and suppresses automatic replay", flush=True)
