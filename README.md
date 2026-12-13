# Donebird

**A little bird tells you when Codex is done.**

Donebird gives Codex CLI turns a short spoken cue on macOS. It uses the built-in `say` command and the Ruby runtime shipped with macOS. The cue is always “Codex turn complete.” Prompts, replies, and project names stay out of speech and Donebird's state.

## Set up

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

## Remove

Stop selecting the profile for new sessions and remove `donebird.config.toml`. The optional state folder is `~/Library/Application Support/Donebird`. It contains settings and hashed turn identifiers with their delivery outcomes. Remove it to reset Donebird or finish uninstalling it. Set `DONEBIRD_STATE_DIR` to an absolute scratch directory when testing with separate state.
