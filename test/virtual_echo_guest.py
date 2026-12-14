"""Drive upstream hassmic-host inside a disposable Linux guest over stdin."""
import base64
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile


def main(binary, port, key):
    with tempfile.TemporaryDirectory(prefix="agent-radio-echo-") as directory:
        state = Path(directory)
        capture, playback = state / "mic.raw", state / "speaker.raw"
        capture.touch()
        playback.touch()
        (state / "api_key").write_text(key + "\n")
        (state / "config").write_text("end_of_request=off\n")
        addresses = state / "addresses"
        addresses.write_text("127.0.0.1\n")
        env = dict(os.environ, HASSMIC_CAP=str(capture), HASSMIC_PLAY=str(playback),
                   HASSMIC_STATE=directory, HASSMIC_FAKE_ADDRS=str(addresses),
                   HASSMIC_ARB_ADDR="127.255.255.255",
                   HASSMIC_LOG_TOPICS="all")
        daemon = subprocess.Popen([
            binary, "-P", "esphome", "-p", port, "-n", "Agent Radio Echo",
            "-L", "-E", "-B", "-V", "-b", "/dev/null", "-z", "0", "-o", "0",
        ], env=env, stdout=sys.stderr)
        try:
            for line in sys.stdin:
                if daemon.poll() is not None:
                    raise RuntimeError(f"hassmic-host exited with {daemon.returncode}")
                command = json.loads(line)
                result = None
                match command["action"]:
                    case "button":
                        daemon.send_signal(signal.SIGUSR2)
                    case "wake":
                        daemon.send_signal(signal.SIGUSR1)
                    case "feed":
                        capture.write_bytes(base64.b64decode(command["pcm"]))
                    case "size":
                        result = playback.stat().st_size
                    case "read":
                        with playback.open("rb") as audio:
                            audio.seek(command["offset"])
                            result = base64.b64encode(audio.read()).decode()
                    case _:
                        raise ValueError("Unknown fixture action")
                print(json.dumps(result), flush=True)
        finally:
            if daemon.poll() is None:
                daemon.terminate()
                try:
                    daemon.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    daemon.kill()
                    daemon.wait()


if __name__ == "__main__":
    main(*sys.argv[1:])
