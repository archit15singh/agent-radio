"""Run the Agent Radio audio smoke test in a disposable Home Assistant instance."""
import argparse
import asyncio
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
from urllib.parse import urlsplit

from homeassistant.auth.const import GROUP_ID_ADMIN
from homeassistant.bootstrap import async_setup_hass
from homeassistant.components.assist_pipeline.pipeline import KEY_ASSIST_PIPELINE, async_create_default_pipeline
from homeassistant.helpers import entity_registry
from homeassistant.runner import RuntimeConfig, configure_event_loop

from assist_audio import replay
from virtual_echo import HOST_PORT, MEDIA_PORT, VirtualEcho, eventually, verify_echo

ROOT = Path(__file__).resolve().parents[1]


async def add_service(hass, domain, port, key=None):
    result = await hass.config_entries.flow.async_init(
        domain, context={"source": "user"}, data={"host": "127.0.0.1", "port": port}
    )
    if key and result.get("step_id") == "encryption_key":
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={"noise_psk": key}
        )
    if result["type"] != "create_entry":
        raise RuntimeError(f"{domain} port {port}: {result.get('errors') or result.get('reason')}")
    return result["result"]


def configure(directory, bridge_port, http_port, token, media_url):
    (directory / "configuration.yaml").write_text(f"""
homeassistant:
  name: Agent Radio test
  country: US
  language: en
  internal_url: "{media_url or f'http://127.0.0.1:{http_port}'}"
  packages: !include_dir_named packages
http:
  server_host: 127.0.0.1
  server_port: {http_port}
conversation:
assist_pipeline:
media_source:
api:
""")
    (directory / "secrets.yaml").write_text(f'donebird_authorization: "Bearer {token}"\n')
    (directory / "packages").mkdir()
    package = (ROOT / "home-assistant/donebird.yaml").read_text()
    (directory / "packages/donebird.yaml").write_text(
        package.replace("127.0.0.1:8765", f"127.0.0.1:{bridge_port}")
    )
    shutil.copytree(ROOT / "home-assistant/custom_sentences", directory / "custom_sentences")


async def run(args):
    configure_event_loop(asyncio.get_running_loop())
    with tempfile.TemporaryDirectory(prefix="agent-radio-voice-") as temporary:
        token = secrets.token_hex(24)
        notify_state = Path(temporary) / "notifications"
        notify_state.mkdir()
        (notify_state / "muted").touch()
        command = [str(ROOT / "agent-radio-assist"), "--port", "0"]
        if args.agent:
            command.extend(["--agent", args.agent])
        if args.verify_desktop:
            command.append("--codex-desktop")
        if args.verify_computer_use:
            command.extend(["--computer-use", args.verify_computer_use])
        workspace = None
        if args.verify_write:
            workspace = Path(temporary) / "project"
            workspace.mkdir()
            command.extend(["--codex-workspace", str(workspace)])
        bridge = await asyncio.create_subprocess_exec(
            *command, env=dict(os.environ, AGENT_RADIO_BRIDGE_TOKEN=token,
                               AGENT_RADIO_STATE_DIR=str(notify_state)),
            stdout=asyncio.subprocess.PIPE,
        )
        try:
            async with asyncio.timeout(10):
                address = (await bridge.stdout.readline()).decode().strip()
            if not address.startswith("Agent Radio Assist listening"):
                raise RuntimeError("Bridge startup failed")
            media_url = f"http://127.0.0.1:{MEDIA_PORT}" if args.lima else None
            configure(Path(temporary), urlsplit(address.split()[-1]).port, args.http_port,
                      token, media_url)
            hass = await async_setup_hass(RuntimeConfig(config_dir=temporary))
            if hass is None:
                raise RuntimeError("Home Assistant startup failed")
            try:
                await hass.async_start()
                stt = await add_service(hass, "wyoming", args.stt_port)
                tts = await add_service(hass, "wyoming", args.tts_port)
                registry = entity_registry.async_get(hass)
                stt_id = next(e.entity_id for e in entity_registry.async_entries_for_config_entry(
                    registry, stt.entry_id) if e.domain == "stt")
                tts_id = next(e.entity_id for e in entity_registry.async_entries_for_config_entry(
                    registry, tts.entry_id) if e.domain == "tts")
                pipeline = await async_create_default_pipeline(hass, stt_id, tts_id, "Agent Radio")
                if pipeline is None:
                    raise RuntimeError("Speech engines do not share the test language")
                hass.data[KEY_ASSIST_PIPELINE].pipeline_store.async_set_preferred_item(pipeline.id)
                user = await hass.auth.async_create_user("Agent Radio test", group_ids=[GROUP_ID_ADMIN])
                refresh = await hass.auth.async_create_refresh_token(
                    user, token_type="long_lived_access_token", client_name="Agent Radio test"
                )
                access_token = hass.auth.async_create_access_token(refresh)
                base_url = f"http://127.0.0.1:{args.http_port}"
                await audio_checks(args, base_url, access_token, pipeline.id, workspace)
                await check_legacy_sentences(hass)
                if args.lima:
                    if args.verify_desktop or args.verify_computer_use:
                        speech, expected = desktop_case(args)
                        subprocess.run([
                            "say", "-v", "Samantha", "-r", "155", "-o",
                            str(args.output / "desktop.aiff"),
                            f"Tell Agent Radio to use Computer Use to {speech}.",
                        ], check=True)
                    else:
                        expected = None
                    async with VirtualEcho(args.lima, args.hassmic, args.http_port) as echo:
                        entry = await add_service(hass, "esphome", HOST_PORT, echo.key)
                        await verify_echo(hass, echo, pipeline.id, entry, args.output / "check.aiff",
                                          args.output, base_url, access_token, desktop_reply=expected)
                await stopped_bridge_check(args, base_url, access_token, pipeline.id, bridge)
            finally:
                await hass.async_stop(force=True)
        finally:
            if bridge.returncode is None:
                bridge.terminate()
                await bridge.wait()


async def check_legacy_sentences(hass):
    for sentence in ("Check Donebird", "Check Birdline", "Check Bird Line"):
        result = await hass.services.async_call(
            "conversation", "process", {"text": sentence, "language": "en"},
            blocking=True, return_response=True,
        )
        reply = result["response"]["speech"]["plain"]["speech"]
        if reply.strip() != "Agent Radio syntax check passed.":
            raise RuntimeError(f"{sentence!r} returned {reply!r}")
    print("PASS installed Assist grammar accepts Donebird, Birdline and Bird Line", flush=True)


def desktop_case(args):
    if args.verify_desktop:
        return "open Calculator and read the display", "draft opened in codex"
    return {
        "calculator": ("open Calculator and read the display", "calculator displays"),
        "locked": ("open Calculator and read the display", "the mac is locked"),
        "linkedin": ("open public LinkedIn in Brave", "brave verified the public about linkedin page"),
    }[args.computer_use_case]


async def audio_checks(args, base_url, token, pipeline, workspace):
    args.output.mkdir(parents=True)
    cases = [
        ("check", "Check Agent Radio.", "Agent Radio syntax check passed"),
    ]
    if args.agent:
        cases.extend([
            ("remember", "Ask Agent Radio. My secret phrase is blue bicycle. "
             "Repeat the phrase.", "blue bicycle"),
            ("recall", "Ask Agent Radio. What is my secret phrase?", "blue bicycle"),
        ])
    for name, words, expected in cases:
        fixture = args.output / f"{name}.aiff"
        subprocess.run(["say", "-v", "Samantha", "-r", "155", "-o", str(fixture), words],
                       check=True)
        result = await replay(base_url, token, fixture, args.output / name, pipeline)
        if "agentradio" not in result["transcript"].casefold().replace(" ", "") or expected.casefold() not in result["reply"].casefold():
            raise RuntimeError(f"{name}: {result!r}")
        print(f'PASS {name}: {result["transcript"]!r} -> {result["reply"]!r}', flush=True)

    silence = args.output / "silence.wav"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                    "anullsrc=r=16000:cl=mono", "-t", "1", str(silence)], check=True)
    try:
        await replay(base_url, token, silence, args.output / "silence", pipeline)
    except RuntimeError as error:
        if not str(error).startswith(("stt-no-text-recognized:", "stt-no-audio-received:")):
            raise
        print("PASS silence: no recognized request", flush=True)
    else:
        raise RuntimeError("Silence returned a spoken reply")

    if args.agent:
        await background_check(args, base_url, token, pipeline, workspace)


async def background_check(args, base_url, token, pipeline, workspace):
    agent_name = "Claude Code" if args.agent == "claude" else "Codex"
    task = args.output / "task.aiff"
    status = args.output / "status.aiff"
    instruction = "Tell Agent Radio to reply with only the words, test complete."
    if workspace:
        instruction = ("Tell Agent Radio to create a file named marker dot T X T. "
                       "Write the words silver maple in it. Then reply test complete.")
    for fixture, words in (
        (task, instruction),
        (status, "Agent Radio status."),
    ):
        subprocess.run(["say", "-v", "Samantha", "-r", "155", "-o", str(fixture), words], check=True)

    result = await replay(base_url, token, task, args.output / "task", pipeline)
    if f"{agent_name} is working" not in result["reply"]:
        raise RuntimeError(f"Background turn was not accepted: {result!r}")
    print(f"PASS queued task: {result['reply']!r}", flush=True)

    async def completed():
        result = await replay(base_url, token, status, args.output / "status", pipeline)
        if f"{agent_name} is working" in result["reply"]:
            return False
        if f"{agent_name} finished" not in result["reply"] or "test complete" not in result["reply"].casefold():
            raise RuntimeError(f"Unexpected background status: {result!r}")
        return result["reply"]

    reply = await eventually(completed, 45)
    print(f"PASS background result: {reply!r}", flush=True)
    if workspace:
        marker = await asyncio.to_thread((workspace / "marker.txt").read_text)
        if "silver maple" not in marker.casefold():
            raise RuntimeError(f"Unexpected workspace marker: {marker!r}")
        print("PASS voice instruction created marker.txt in the opted-in disposable workspace",
              flush=True)


async def stopped_bridge_check(args, base_url, token, pipeline, bridge):
    bridge.terminate()
    await bridge.wait()
    result = await replay(base_url, token, args.output / "check.aiff",
                          args.output / "bridge-down", pipeline)
    if "Agent Radio could not answer" not in result["reply"]:
        raise RuntimeError(f"Expected spoken failure: {result!r}")
    print("PASS stopped bridge: spoken failure", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--agent", choices=["codex", "claude"])
    parser.add_argument("--http-port", type=int, default=18764)
    parser.add_argument("--stt-port", type=int, default=19031)
    parser.add_argument("--tts-port", type=int, default=19032)
    parser.add_argument("--lima", help="Verify ESPHome in this running Lima guest")
    parser.add_argument("--hassmic", default="/tmp/echo-dot-assist/build/hassmic-host")
    parser.add_argument("--verify-write", action="store_true",
                        help="Allow a Codex voice task to write in a disposable workspace")
    desktop = parser.add_mutually_exclusive_group()
    desktop.add_argument("--verify-desktop", action="store_true",
                         help="Open a Calculator request as a Codex desktop draft from virtual Echo audio")
    desktop.add_argument("--verify-computer-use", metavar="PEEKABOO",
                         help="Run the opted-in App Server Computer Use path from virtual Echo audio")
    parser.add_argument("--computer-use-case", choices=["calculator", "locked", "linkedin"], default="calculator")
    args = parser.parse_args()
    if args.lima and (not args.lima.replace("-", "").isalnum() or not args.hassmic.startswith("/")):
        parser.error("Specify a Lima instance name and an absolute guest binary path")
    if args.verify_write and args.agent != "codex":
        parser.error("--verify-write requires --agent codex")
    if (args.verify_desktop or args.verify_computer_use) and not args.lima:
        parser.error("Desktop verification requires --lima")
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
