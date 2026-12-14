# Agent Radio

**Talk to the coding agents on your Mac.**

Give Codex or Claude Code an instruction, ask how it's going, and hear when it finishes. Agent Radio connects your agents to Home Assistant Assist and uses `echo-dot-assist` to make an Echo Dot a voice endpoint. [Upstream Echo integration](https://github.com/Gamer92000/echo-dot-assist)

Start with the terminal demo or recorded audio. Voice requests and progress are verified with live Codex and the upstream virtual Echo. The Claude Code adapter needs a signed-in CLI for a live run. [Verification results](docs/voice-verification.md)

## Try the terminal demo

Run from the clone. No Echo, microphone, or Codex account is required for the offline demo.

```sh
./agent-radio-voice --audio
```

Press Enter to simulate the Echo's action button, then type what you would say. Try `check Agent Radio` to run a local syntax check and get a reply. Other input is echoed back in offline mode. With `--audio`, each reply produces an AIFF file and the terminal prints its path. Remove `--audio` for text-only replies. Type `:quit` at the button prompt to exit.

The live mode uses your existing Codex CLI sign-in.

```sh
./agent-radio-voice --codex --audio
```

Give Codex a test call sign and ask for it on the next turn. The emulator creates a fresh read-only Codex session in a temporary working directory and resumes that same session for each follow-up. Shell tools, plugins, and hooks are disabled for these runs. Codex sends the conversation to its default provider and can retain it in local session history. The fixed `check Agent Radio` command still runs locally.

For recorded speech and the upstream virtual Echo, see the [voice test guide](docs/voice-verification.md).

## Enable Codex completion announcements

The announcement is always “Codex turn complete.” Prompts, replies, and project names stay out of the announcement and its delivery records.

Use a current Codex CLI with named config profiles and a Mac with `/usr/bin/ruby` and `/usr/bin/say`. Agent Radio was tested with Codex CLI 0.170.0.

1. Clone this repository to a stable location.
2. Create `~/.codex/agent-radio.config.toml` (or put it in your custom `CODEX_HOME`). Add this line using the actual absolute path.

   ```toml
   notify = ["/absolute/path/to/agent-radio/agent-radio", "notify"]
   ```

   If you already have a `notify` command, append its executable and arguments to the array after `"notify"`. Agent Radio forwards the original payload to it, even when speech is muted, quiet, or suppressed as a duplicate.

3. Run a smoke test with the profile.

   ```sh
   codex exec --profile agent-radio "Reply with Agent Radio ready. Use no tools."
   ```

Use `codex --profile agent-radio` for a new interactive CLI session. The cue signals the Codex [turn completion event](https://learn.chatgpt.com/docs/config-file/config-advanced#notifications). Check the Codex session for task and test results.

## Controls

Run these from the clone.

```sh
./agent-radio status
./agent-radio mute
./agent-radio unmute
./agent-radio quiet 22:00 08:00
./agent-radio quiet off
```

Quiet hours are off initially and follow the Mac's local time. The start is inclusive and the end is exclusive. Overnight windows are supported. Mute affects future cues. Agent Radio remembers each thread and turn pair for 24 hours, including muted and quiet events, so retries and concurrent deliveries produce at most one cue. The Mac's selected audio output and volume apply.

## Disable announcements

Stop selecting the profile for new sessions and remove the profile file you installed. The state folder contains settings and hashed turn identifiers with their delivery outcomes. A fresh installation uses `~/Library/Application Support/Agent Radio`. Existing Birdline and Donebird state folders are recognized. Set `AGENT_RADIO_STATE_DIR` to an absolute scratch directory when testing with separate state.

## Try Home Assistant Assist without an Echo

The bridge accepts an Assist transcript and returns text for Home Assistant to speak. Start it in the foreground on the same host as Home Assistant. It listens on loopback only and uses the host Ruby runtime with WEBrick.

```sh
export AGENT_RADIO_BRIDGE_TOKEN="$(/usr/bin/openssl rand -hex 24)"
./agent-radio-assist
```

To exercise the bridge from another terminal, use the same token value in that shell.

```sh
curl --fail-with-body http://127.0.0.1:8765/v1/assist \
  -H "Authorization: Bearer $AGENT_RADIO_BRIDGE_TOKEN" \
  -H 'Content-Type: application/json' \
  --data '{"text":"check Agent Radio"}'
```

For a Home Assistant instance on the same host, merge [the REST command and intent script](home-assistant/donebird.yaml) into your configuration or an enabled Home Assistant package. Copy [the English sentences file](home-assistant/custom_sentences/en/donebird.yaml) to `custom_sentences/en/donebird.yaml` in your Home Assistant configuration directory. In Home Assistant's `secrets.yaml`, add `donebird_authorization: "Bearer YOUR_TOKEN"` using the bridge's token. Restart Home Assistant and type **check Agent Radio** or **ask Agent Radio what you can do** in Assist. A separate VM or host needs its own secure connection to the Mac.

Run `./agent-radio-assist --agent codex` or `./agent-radio-assist --agent claude` to start a dedicated session using the selected CLI's sign-in. Requests share that session for the lifetime of the bridge, so use it with one trusted user. The bridge starts in demo mode by default. Stop it with Ctrl-C.

| Say | What happens |
| --- | --- |
| “Check Agent Radio” | Run a fixed local syntax check and hear the result. |
| “Ask Agent Radio what my last instruction was” | Get a short reply from the selected agent's session. |
| “Tell Agent Radio to summarize our conversation” | Start a background turn and receive a completion cue. |
| “Agent Radio status” | Hear whether the agent is ready, working, finished, or failed. |

Agent tools are disabled by default. For a trusted **Codex** project, start the bridge with `--agent codex --codex-workspace /absolute/path/to/project` to permit background requests to run with Codex's workspace-write sandbox. This startup flag grants write access for spoken “Tell Agent Radio” requests. “Ask Agent Radio” stays read-only. Use the CLI's chosen provider for live agent requests and the local speech pipeline for audio.

## Use native ChatGPT Computer Use from Assist

Start the bridge from your signed-in macOS desktop session:

```sh
./agent-radio-assist --agent codex --computer-use
```

Say **“Tell Agent Radio to use Computer Use to open LinkedIn in my signed-in browser.”** Agent Radio opens a draft in desktop Codex and Assist speaks a confirmation. Review the draft and press **Send**. ChatGPT handles the app permissions, uses the selected browser session if available, and shows its result in the desktop chat. The same handoff works for desktop apps such as DaVinci Resolve. [Computer Use setup](https://learn.chatgpt.com/docs/computer-use) · [Desktop draft links](https://learn.chatgpt.com/docs/app/commands#chats)

The supported Echo handoff stops at the draft. For a voice conversation with native Computer Use and spoken results, use ChatGPT Voice on a paired iPhone or in the desktop app, where available. [ChatGPT Voice](https://learn.chatgpt.com/docs/features/voice)

The previous `--codex-desktop` flag is an alias. If you used `--computer-use /path/to/peekaboo`, remove the path. The bridge accepts that older form during migration and opens a native Codex draft.

## Send completion cues to a satellite

In the environment that launches Codex or the bridge, set `AGENT_RADIO_HA_URL` to your same-host Home Assistant origin (defaults to `http://127.0.0.1:8123`), `AGENT_RADIO_HA_SATELLITE` to the target `assist_satellite` entity, and `AGENT_RADIO_HA_TOKEN` to a Home Assistant access token kept outside the repo. The same mute, quiet-hours and duplicate logic applies. If Home Assistant rejects a request or its response is lost, Agent Radio records the outcome and suppresses automatic replay of that event. Unset the satellite variable to return to Mac speech.

## Upgrading from Birdline or Donebird

Existing `birdline` and `donebird` executable paths, `BIRDLINE_*` and `DONEBIRD_*` settings, and Codex profiles still work. Agent Radio preserves existing notification state, including mute and quiet hours. New configurations can use the `agent-radio` executables and `AGENT_RADIO_*` settings.

Replace your installed Home Assistant package and sentences with the versions above, using the same destination filenames and secret. After Home Assistant reloads, it accepts “Agent Radio,” “Birdline,” and “Donebird.”
