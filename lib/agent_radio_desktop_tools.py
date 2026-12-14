"""The only Mac operations exposed to the voice-owned Codex thread."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time


SERVER = "agent_radio_desktop"
TOOL = "run_requested_check"
BRAVE = Path("/Applications/Brave Browser.app/Contents/MacOS/Brave Browser")
RESOLVE = "DaVinci Resolve"
CALCULATOR = "com.apple.calculator"
PHRASES = {
    "calculator": r"(?:open|check|inspect) calculator(?: and read (?:the|its) display)?|read (?:the )?calculator(?: display)?",
    "resolve": r"(?:open|check|inspect) da ?vinci resolve(?: and (?:read|check) (?:the )?project manager)?",
    "brave": r"(?:check|test|verify) brave(?: browser)?",
    "linkedin": r"(?:open|check|read|inspect) (?:public )?linked ?in(?: in brave)?",
}
LABELS = {"calculator": "Calculator", "resolve": "DaVinci Resolve", "brave": "Brave", "linkedin": "public LinkedIn"}


def operation_for(text):
    phrase = " ".join(text.casefold().strip(" .?!").split())
    return next((name for name, pattern in PHRASES.items() if re.fullmatch(pattern, phrase)), None)


def command(*args, timeout=12):
    return subprocess.run(args, text=True, capture_output=True, timeout=timeout, check=True).stdout


def locked():
    state = command("/usr/sbin/ioreg", "-n", "Root", "-d1", timeout=4)
    return '"CGSSessionScreenIsLocked"=Yes' in state


class DesktopError(RuntimeError):
    """A failure message suitable for speech."""


class DesktopTools:
    def __init__(self, root, peekaboo, playwright):
        self.root = root
        self.peekaboo = peekaboo
        self.playwright = playwright

    def peek(self, *args):
        return command(self.peekaboo, *args, "--no-remote")

    def check(self, operation):
        if operation == "linkedin":
            return self.linkedin()
        if locked():
            raise DesktopError("The Mac is locked. Unlock it to use Computer Use.")
        permissions = json.loads(self.peek("permissions", "status", "--json"))["data"]["permissions"]
        if any(entry["isRequired"] and not entry["isGranted"] for entry in permissions):
            raise DesktopError("Peekaboo needs macOS Accessibility and Screen Recording permission.")
        return {"calculator": self.calculator, "resolve": self.resolve, "brave": self.brave}[operation]()

    def calculator(self):
        self.peek("app", "launch", "--bundle-id", CALCULATOR, "--foreground", "--wait-for-window")
        tree = self.peek("see", "--app", CALCULATOR, "--tree", "--no-screenshot", "--fresh")
        display = re.search(r'Edit field value="([0-9,.−+Ee%\- ]{1,64})"', tree)
        if not display:
            raise DesktopError("Calculator opened, but I could not verify its display.")
        return f"Calculator displays {display[1]}."

    def resolve(self):
        self.peek("app", "launch", RESOLVE, "--foreground")
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            try:
                tree = self.peek("see", "--app", RESOLVE, "--tree", "--no-screenshot")
            except subprocess.CalledProcessError:
                tree = ""
            if "Project Manager" in tree and "New Project" in tree:
                return "DaVinci Resolve is open at Project Manager."
            time.sleep(0.4)
        raise DesktopError("DaVinci Resolve opened, but I could not verify Project Manager.")

    def brave(self):
        with tempfile.TemporaryDirectory(prefix="brave-", dir=self.root) as directory:
            profile = Path(directory)
            fixture = profile / "fixture.html"
            fixture.write_text("""<!doctype html><title>Agent Radio Brave Check</title>
<h1>Agent Radio Brave Check</h1><button onclick="document.querySelector('output').textContent='Agent Radio click confirmed'">Confirm Brave check</button><output></output>""",
                               encoding="utf-8")
            process = subprocess.Popen(
                [BRAVE, f"--user-data-dir={profile / 'profile'}", "--no-first-run", "--no-default-browser-check",
                 "--disable-sync", "--force-renderer-accessibility", f"--app={fixture.as_uri()}"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            try:
                return self.brave_click(process.pid)
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()

    def brave_click(self, pid):
        target = f"PID:{pid}"
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            try:
                windows = json.loads(self.peek("window", "list", "--app", target, "--json"))
                window = next((str(item["window_id"]) for item in windows["data"]["windows"]
                               if item.get("window_title") == "Agent Radio Brave Check"), None)
                if window:
                    args = ("see", "--app", target, "--window-id", window, "--tree", "--no-screenshot", "--fresh")
                    tree = self.peek(*args)
                    button = re.search(r"(elem_\d+)\s+\[button\]\s+Confirm Brave check\b", tree)
                    snapshot = re.search(r"Snapshot ID:\s*(ps1_[a-f0-9]{32})", tree)
                    if button and snapshot:
                        break
            except (KeyError, subprocess.CalledProcessError):
                pass
            time.sleep(0.4)
        else:
            raise DesktopError("Brave opened, but the test button was unavailable.")
        self.peek("click", "--window-id", window, "--on", button[1], "--snapshot", snapshot[1])
        if "Agent Radio click confirmed" not in self.peek(*args):
            raise DesktopError("Brave received the click, but I could not verify the result.")
        return "Brave clicked the test button and verified the result."

    def linkedin(self):
        if not self.playwright:
            raise DesktopError("Set the Playwright module path to check public LinkedIn in Brave.")
        browser = Path(__file__).with_name("agent_radio_browser.cjs")
        return command("node", browser, self.playwright, BRAVE, timeout=18).strip()


def run_request(tools):
    request_file = tools.root / "request.json"
    claimed = tools.root / "claimed.json"
    try:
        os.replace(request_file, claimed)
    except FileNotFoundError:
        return "No voice operation is pending.", True
    request = json.loads(claimed.read_text())
    try:
        reply = tools.check(request["operation"])
        failed = False
    except DesktopError as error:
        reply, failed = str(error), True
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        reply = f"I could not verify {LABELS[request['operation']]}."
        failed = True
    (tools.root / "result.json").write_text(json.dumps({"id": request["id"], "reply": reply, "failed": failed}))
    return reply, failed


def mcp(tools):
    for line in sys.stdin:
        message = json.loads(line)
        if "id" not in message:
            continue
        method = message["method"]
        params = message.get("params", {})
        response = {"id": message["id"], "jsonrpc": "2.0"}
        if method == "initialize":
            result = {"protocolVersion": params["protocolVersion"], "capabilities": {"tools": {}},
                      "serverInfo": {"name": SERVER, "version": "1"}}
        elif method == "tools/list":
            result = {"tools": [{"name": TOOL, "description": "Perform the current voice-authorized Mac check.",
                                 "inputSchema": {"type": "object", "properties": {},
                                                 "additionalProperties": False}}]}
        elif method == "tools/call" and params.get("name") == TOOL and not params.get("arguments"):
            reply, failed = run_request(tools)
            result = {"content": [{"type": "text", "text": reply}], "isError": failed}
        elif method == "ping":
            result = {}
        else:
            response["error"] = {"code": -32602, "message": "Use the fixed, no-argument desktop tool."}
            print(json.dumps(response), flush=True)
            continue
        print(json.dumps(dict(response, result=result)), flush=True)


if __name__ == "__main__":
    mcp(DesktopTools(Path(sys.argv[1]), sys.argv[2], sys.argv[3]))
