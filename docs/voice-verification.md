# Verify Agent Radio voice without an Echo Dot

The lab uses real Home Assistant, open-ended Whisper recognition, and Piper speech synthesis. The bridge and speech services listen on loopback. The virtual Echo uses the upstream Linux host build and exchanges audio with Home Assistant over ESPHome through local SSH forwards. A generated speech fixture acts as its microphone. The harness saves the captured speaker audio as a playable WAV.

## Results from the Mac mini

| Stage | Result |
| --- | --- |
| Assist audio | Whisper transcribed the spoken check, Piper returned playable audio, silence produced no request, and a stopped bridge produced a spoken error. The test uses voice activity detection to reject silence before transcription. |
| Live Codex | Codex recalled “blue bicycle” on a follow-up, reported progress for a background request, and created the expected marker in an explicitly selected disposable workspace. |
| Upstream virtual Echo | The daemon started and cancelled listening with a simulated button, then captured spoken replies after a button press and software wake event. A spoken follow-up returned the same Codex call sign through the satellite. |
| Desktop handoff | The virtual Echo transcribed the Calculator request, macOS accepted the Codex chat link, and the satellite captured the spoken handoff confirmation. Sending the desktop draft and reading Calculator remain a separate manual check. |
| Completion | A real CLI turn produced one cue and forwarded the original payload. Replay, mute and quiet hours produced no extra playback. A fresh turn played after unmute. An unavailable satellite returned failure and suppressed replay. |
| Claude Code | Session resume and API-error handling passed with a CLI fixture. A live run requires a signed-in Claude Code CLI. |
| Phone and physical Dot | Live playback on the phone and physical Dot acceptance are pending. |

## Run the audio smoke test

Use macOS with FFmpeg on `PATH`, a Python 3.15 virtual environment for Home Assistant and a separate Python 3.13 environment for the speech services. Run from the Agent Radio checkout. In the commands below `lab` is a new scratch directory and the terminals share its path.

```sh
lab="$(mktemp -d)"
python3.15 -m venv "$lab/ha"
"$lab/ha/bin/pip" install 'homeassistant==2026.12.2'
python3.13 -m venv "$lab/speech"
"$lab/speech/bin/pip" install 'wyoming-faster-whisper==3.12.0' 'wyoming-piper==2.5.6'
```

Run each speech service in its own terminal. The first startup downloads the models into the scratch directory.

```sh
"$lab/speech/bin/python" -m wyoming_faster_whisper \
  --model base.en --stt-library faster-whisper --language en \
  --vad-filter --initial-prompt 'The voice assistant is named Agent Radio.' \
  --uri tcp://127.0.0.1:19031 --data-dir "$lab/whisper" --download-dir "$lab/whisper"
```

```sh
"$lab/speech/bin/python" -m wyoming_piper \
  --voice en_US-lessac-medium --uri tcp://127.0.0.1:19032 \
  --data-dir "$lab/piper" --download-dir "$lab/piper"
```

In a third terminal, run the smoke. Omit `--agent codex` for the offline check, or choose `--agent claude` with a signed-in Claude Code CLI. The first Home Assistant startup may install integration requirements.

```sh
"$lab/ha/bin/python" -B test/verify_voice.py "$lab/results" --agent codex
```

The output directory contains the recognized transcript, reply text and playable `reply.wav` for each case. The test also sends silence and checks the spoken fallback with the bridge stopped. Add `--verify-write` with Codex to speak an instruction that creates a marker in a disposable project and verify the resulting file.

## Add the virtual Echo

Start a disposable Debian Lima instance. The lab pins the upstream revision and builds the host daemon without flashing or fetching Echo firmware.

```sh
limactl start -y --name=agent-radio-e2e --vm-type=vz --mount-none --containerd=none \
  --cpus=2 --memory=2 --disk=6 template:debian
limactl shell agent-radio-e2e -- bash -c '
  set -e
  sudo apt-get update
  sudo apt-get install -y --no-install-recommends git ca-certificates make gcc libc6-dev pkg-config libopus-dev zlib1g-dev python3
  git init -q "$HOME/agent-radio-echo-upstream"
  cd "$HOME/agent-radio-echo-upstream"
  git fetch --depth=1 https://github.com/Gamer92000/echo-dot-assist.git 637c60a0972b75108f510a67c1683f626dd1e92d
  git checkout --detach FETCH_HEAD
  make -j2 build/hassmic-host
'
guest_binary="$(limactl shell agent-radio-e2e -- sh -c 'realpath "$HOME/agent-radio-echo-upstream/build/hassmic-host"')"
"$lab/ha/bin/python" -B test/verify_voice.py "$lab/echo-results" \
  --agent codex --verify-write --lima agent-radio-e2e --hassmic "$guest_binary"
```

The optional Lima stage requires signed-in Codex for the real completion event. It tests button cancellation, button and software-wake speech runs, and captures satellite completion audio. After testing, stop the two speech services and run `limactl stop agent-radio-e2e`. The test itself stops Home Assistant, the bridge, the virtual satellite, and its SSH forwards.

Add `--verify-desktop` to send the Calculator request through the virtual Echo's microphone and save the handoff confirmation in `echo-desktop.wav`. On the Mac, check the Calculator prompt in the new desktop Codex composer. Press Send and respond to any app or macOS permission prompts to test the GUI action separately. The harness checks the draft handoff reply. [Desktop chat links](https://learn.chatgpt.com/docs/app/commands#chats)

To verify the App Server route instead, set the desktop Python and optional Playwright paths from the README and run:

```sh
"$lab/ha/bin/python" -B test/verify_voice.py "$lab/computer-use-results" \
  --verify-computer-use "$(command -v peekaboo)" \
  --lima agent-radio-e2e --hassmic "$guest_binary"
```

The default checks Calculator on an unlocked Mac. Use `--computer-use-case locked` to check its spoken refusal on a locked Mac, or `--computer-use-case linkedin` to verify the signed-out Brave route. Each run saves the captured result in `echo-desktop.wav`.

## Phone and Echo Dot acceptance

Use the same Whisper and Piper pipeline in your Home Assistant installation and add the Agent Radio package and sentences as shown in the README. Open native Assist in the Home Assistant Companion app. Say “Check Agent Radio,” then try a question and a follow-up. The phone should speak both replies. The Companion client must be able to reach Home Assistant over the local network. [Assist on iPhone](https://www.home-assistant.io/voice_control/apple) · [Assist on Android](https://www.home-assistant.io/voice_control/android/)

Once the physical Dot is available and its firmware work is approved, select that same pipeline for the Dot's ESPHome satellite. Choose its `assist_satellite` entity for completion cues. Repeat the checks from the usual seat, including the hardware action button, wake word, microphone mute and speaker audibility. [End-to-end plan](voice-e2e-plan.md)
