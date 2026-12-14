# Agent Radio end-to-end plan

The target experience is to press the Echo Dot's action button, give Codex or Claude Code an instruction, ask how it's going, and hear a short completion cue without checking the Mac. Build the full software path with recorded audio, then use a phone to hear it live. The purchased Dot takes over capture and playback after the software path passes.

See the [voice verification guide](voice-verification.md) for the current test results and commands.

**Starting point.** The local Assist bridge recognizes typed commands through real Home Assistant, can run a fixed local check, and can resume its own read-only Codex session. The bridge HTTP suite passes with four tests and 15 assertions. The Mac's completion notifier already handles mute, quiet hours, and duplicates. Audio through Assist, satellite delivery, Claude Code, and routing to a session selected by the user are the new work.

## How the pieces connect

```text
Recorded audio / phone / Echo Dot
  → Home Assistant Assist → speech recognition → Agent Radio intent
  → Mac-local Agent Radio bridge → selected Codex or Claude Code session
  → Home Assistant speech synthesis → requester's playback

Agent completion → Agent Radio notification controls
  → Home Assistant satellite announcement → configured room speaker
```

Keep Home Assistant and the bridge on the Mac for the first test. Run the upstream satellite in a disposable Lima Linux guest. Give the guest a local path to fetch Home Assistant's speech audio, and verify that path before testing commands. Keep the bridge on loopback. Expose Home Assistant to the trusted local network only when needed for the phone and Dot. Use temporary config, credentials and state for the tests.

## Build and verification sequence

| Phase | Build | Evidence required to move on |
| --- | --- | --- |
| 1. Recorded speech to spoken reply | Reuse the existing bridge and Assist package. Add a small replay runner using the Assist WebSocket API, local Whisper speech recognition, and Piper speech synthesis. Use short prerecorded English commands. Start with the fixed check, then enable the dedicated Codex session. | “Check Agent Radio” returns the expected local result. A two-turn call-sign exchange recalls the answer from the same live Codex thread. Assert the transcript and reply, download the TTS artifact, and verify it decodes to non-silent audio. Replay silence and test a stopped bridge to distinguish no input from a spoken failure. |
| 2. Virtual Echo over ESPHome | Pin an upstream `echo-dot-assist` revision, compile `hassmic-host` in Lima, register it as an ESPHome device in real Home Assistant, and reuse the same recordings. Use the upstream button fixture and playback file. | A simulated press starts one run. The same phrases are recognized, and a reply is written to the daemon's playback file. A second press while listening cancels the run. Run a separate software wake-event check after the button path passes. |
| 3. Completion, mute and duplicate delivery | Add an opt-in satellite output to the existing completion notifier. Use Home Assistant's announcement action and the configured satellite. Preserve the current Mac speech output as the default. Keep a **single** mute, quiet-hours, and deduplication decision ahead of whichever output is selected. | Finish a real CLI turn with the Agent Radio profile and capture exactly one announcement in the virtual satellite's playback file. Replay the same event, including concurrently, and observe zero additional announcements. Check mute, unmute with a fresh turn, quiet hours, and unavailable-satellite behavior. Verify that the existing notification handler still receives its original payload. |
| 4. Phone demo | Use native Home Assistant Companion Assist on a phone connected to the test Home Assistant. Use an Action Button shortcut on a compatible iPhone or open Assist directly. | Speak the local check and two follow-up turns, and hear the replies through the phone. Use the virtual satellite for the unsolicited completion test until the Dot is available. |
| 5. Codex and Claude Code control | Add explicit session selection on the Mac. Start with a read-only, Agent Radio-managed session per agent. Add a short progress response sourced from actual agent events, followed by a completion cue. Assess supported session APIs before enabling writes to a user-selected project or connecting an already-running interactive session. Build this once the headless path works. It can proceed while waiting for the phone demo or hardware. | Each agent answers two related turns on the correct session, preserves context, and reports a real status. Check invalid and stale session selection, busy agents, and timed-out requests. In a disposable project, verify that a user-authorized instruction can run under the agent's normal permission flow and that a completion cue is tied to the resulting turn. |
| 6. Physical Echo Dot acceptance | After purchase and explicit firmware approval, verify the exact model and upstream support, then onboard it with `echo-dot-assist` in ESPHome mode. Point Home Assistant at the same pipeline and choose the Dot as the announcement target. | From your usual seat, give an instruction, ask for progress, and hear a reply and one later completion cue. Check the actual action button, wake word, hardware microphone mute, room audibility, and reconnection. Repeat the announcement mute and deduplication checks with the physical device. |

## Decisions for the pilot

- **Push-to-talk first.** The action button gives a clear start and lets us validate the workflow before relying on wake-word detection or conversation timing.
- **Explicit target selection on the Mac.** Start with one trusted user's selected agent and session. Keep progress grounded in events such as working, awaiting approval, completed, or failed. Send ambiguous or busy requests back as a short status. The current bridge owns its Codex session. Existing interactive sessions need a verified supported integration before they can accept voice turns. [Codex App Server](https://learn.chatgpt.com/docs/app-server) · [Claude Code CLI reference](https://code.claude.com/docs/en/cli-reference)
- **Announce completion once.** Keep the cue generic. Use the existing thread-and-turn identity for Codex CLI events, and define an equivalent stable identity before enabling other event sources. Bound the Home Assistant request. If dispatch times out after submission, treat delivery as unknown and suppress automatic resend or fallback for that event.
- **Make the lab easy to remove.** Pin the versions that pass, use foreground or disposable services, keep test data outside normal notification state, and record tested versions and results. Stop test processes and remove temporary secrets after each run. Switching off the satellite output returns the notifier to Mac speech.

Start with one runnable test that says “Check Agent Radio” and leaves behind the transcript, reply, and playable audio. Add the live Codex recall test before moving to the virtual Echo.

[Emulator research](echo-dot-emulator-research.md) · [Assist pipeline API](https://contributors.home-assistant.io/core/internals/assist-pipelines/) · [Upstream host build](https://github.com/Gamer92000/echo-dot-assist/blob/main/DEVELOPMENT.md) · [Satellite announcement action](https://www.home-assistant.io/actions/assist_satellite.announce/)
