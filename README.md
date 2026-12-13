# Donebird

**A little bird tells you when Codex is done.**

Our goal is to use [echo-dot-assist](https://github.com/Gamer92000/echo-dot-assist) to turn an Echo Dot into a voice interface for Claude Code and Codex on your Mac mini, so you can give instructions, check progress, and hear when work is done.

Donebird is a macOS experiment in talking to coding agents from across the room. It can announce completed Codex CLI turns and simulate a two-way voice conversation before an Echo Dot is connected. Both features use the Ruby runtime shipped with macOS, and audio uses the built-in `say` command.

## Try the Echo Dot emulator

Run from the clone. No Echo, microphone, or Codex account is required for the offline demo.

```sh
./donebird-voice --audio
```

Press Enter to simulate the Echo's action button, then type what you would say. Try `check Donebird` to run a local syntax check and get a reply. Other input is echoed back in offline mode. With `--audio`, each reply produces an AIFF file and the terminal prints its path. Remove `--audio` for text-only replies. Type `:quit` at the button prompt to exit.

The live mode uses your existing Codex CLI sign-in.

```sh
./donebird-voice --codex --audio
```

Give Codex a test call sign and ask for it on the next turn. The emulator creates a fresh read-only Codex session in a temporary working directory and resumes that same session for each follow-up. Shell tools, plugins, and hooks are disabled for these runs. Codex sends the conversation to its default provider and can retain it in local session history. The fixed `check Donebird` command still runs locally.

Echo microphone capture, wake-word input, and the link to Home Assistant are future work. The hardware pilot will start with a read-only request and a spoken reply through the Dot.

## Enable Codex completion announcements

The announcement is always “Codex turn complete.” Prompts, replies, and project names stay out of the announcement and its delivery records.

Use a current Codex CLI with named config profiles and a Mac with `/usr/bin/ruby` and `/usr/bin/say`. Donebird was tested with Codex CLI 0.170.0.

1. Clone this repository to a stable location.
2. Create `~/.codex/donebird.config.toml` (or put it in your custom `CODEX_HOME`). Add this line using the actual absolute path.

   ```toml
   notify = ["/absolute/path/to/donebird/donebird", "notify"]
   ```

   If you already have a `notify` command, append its executable and arguments to the array after `"notify"`. Donebird forwards the original payload to it, even when speech is muted, quiet, or suppressed as a duplicate.

3. Run a smoke test with the profile.

   ```sh
   codex exec --profile donebird "Reply with Donebird ready. Use no tools."
   ```

Use `codex --profile donebird` for a new interactive CLI session. The cue signals the Codex [turn completion event](https://learn.chatgpt.com/docs/config-file/config-advanced#notifications). Check the Codex session for task and test results.

## Controls

Run these from the clone.

```sh
./donebird status
./donebird mute
./donebird unmute
./donebird quiet 22:00 08:00
./donebird quiet off
```

Quiet hours are off initially and follow the Mac's local time. The start is inclusive and the end is exclusive. Overnight windows are supported. Mute affects future cues. Donebird remembers each thread and turn pair for 24 hours, including muted and quiet events, so retries and concurrent deliveries produce at most one cue. The Mac's selected audio output and volume apply.

## Disable announcements

Stop selecting the profile for new sessions and remove `donebird.config.toml`. The optional state folder is `~/Library/Application Support/Donebird`. It contains settings and hashed turn identifiers with their delivery outcomes. Remove it to reset Donebird or finish uninstalling it. Set `DONEBIRD_STATE_DIR` to an absolute scratch directory when testing with separate state.
