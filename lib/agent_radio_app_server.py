"""Run a dedicated Codex App Server and expose a line protocol to the Assist bridge."""
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import uuid

import aiohttp

from agent_radio_desktop_tools import LABELS, SERVER, TOOL, locked, operation_for


class AppServer:
    def __init__(self, root, peekaboo, playwright):
        self.root = root
        self.socket = root / "codex.sock"
        self.workspace = root / "workspace"
        self.workspace.mkdir()
        self.peekaboo = peekaboo
        self.playwright = playwright
        self.thread = None
        self.next_id = 0

    def arguments(self):
        # Discover the user's effective CLI config in the same disposable directory.
        # Leave that config alone and disable its MCPs on this process only.
        features = [flag for name in ("apps", "plugins", "hooks", "shell_tool",
                                      "computer_use", "skill_mcp_dependency_install")
                    for flag in ("--disable", name)]
        entries = json.loads(subprocess.check_output(
            ["codex", *features, "mcp", "list", "--json"], cwd=self.workspace, timeout=6
        ))
        if any(entry["name"] == SERVER for entry in entries):
            raise RuntimeError("An MCP server already uses Agent Radio's reserved name.")
        args = ["codex", "app-server", "--listen", f"unix://{self.socket}", *features,
                "-c", 'web_search="disabled"', "-c", "notify=[]"]
        for entry in entries:
            key = entry["name"]
            if not re.fullmatch(r"[A-Za-z0-9_-]+", key):
                raise RuntimeError("Could not isolate the configured MCP servers.")
            args.extend(["-c", f"mcp_servers.{key}.enabled=false"])
        driver = Path(__file__).with_name("agent_radio_desktop_tools.py")
        driver_args = [str(driver), str(self.root), self.peekaboo, self.playwright]
        args.extend(["-c", f"mcp_servers.{SERVER}.command={json.dumps(sys.executable)}",
                     "-c", f"mcp_servers.{SERVER}.args={json.dumps(driver_args)}",
                     "-c", f'mcp_servers.{SERVER}.tools.{TOOL}.approval_mode="approve"'])
        return args

    @asynccontextmanager
    async def connect(self):
        process = await asyncio.create_subprocess_exec(
            *self.arguments(), cwd=self.workspace,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            for _ in range(60):
                if self.socket.is_socket():
                    break
                if process.returncode is not None:
                    raise RuntimeError("Codex App Server exited during startup.")
                await asyncio.sleep(0.1)
            else:
                raise RuntimeError("Codex App Server did not create its socket.")
            async with aiohttp.ClientSession(connector=aiohttp.UnixConnector(path=str(self.socket))) as client:
                async with client.ws_connect("http://localhost/", max_msg_size=2**20) as connection:
                    self.connection = connection
                    await self.request("initialize", {"clientInfo": {"name": "agent-radio", "version": "1"}})
                    await connection.send_json({"method": "initialized"})
                    yield
        finally:
            if process.returncode is None:
                process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), 3)
                except TimeoutError:
                    process.kill()
                    await process.wait()

    async def receive(self):
        while True:
            frame = await self.connection.receive_json()
            if "method" not in frame or "id" not in frame:
                return frame
            # No spoken phrase can accept a new tool or permission request.
            response = {"id": frame["id"]}
            if frame["method"] == "mcpServer/elicitation/request":
                response["result"] = {"action": "decline", "content": None}
            else:
                response["error"] = {"code": -32601, "message": "Agent Radio does not grant new permissions."}
            await self.connection.send_json(response)

    async def request(self, method, params):
        self.next_id += 1
        await self.connection.send_json({"id": self.next_id, "method": method, "params": params})
        while True:
            frame = await self.receive()
            if frame.get("id") == self.next_id:
                if "error" in frame:
                    raise RuntimeError("Codex App Server rejected the request.")
                return frame["result"]

    async def run(self, operation):
        if self.thread is None:
            started = await self.request("thread/start", {
                "cwd": str(self.workspace), "sandbox": "read-only", "approvalPolicy": "on-request",
            })
            self.thread = started["thread"]["id"]
            console = shlex.join(["codex", "--remote", f"unix://{self.socket}", "resume", self.thread])
            print(f"Agent Radio Codex console: {console}", file=sys.stderr, flush=True)
        request = self.root / "request.json"
        result = self.root / "result.json"
        result.unlink(missing_ok=True)
        ticket = uuid.uuid4().hex
        request.write_text(json.dumps({"id": ticket, "operation": operation}))
        try:
            turn = await self.request("turn/start", {"threadId": self.thread, "input": [
                {"type": "text", "text": f"Run the authorized {LABELS[operation]} check using "
                 f"{SERVER}.{TOOL} exactly once. Report what the tool verified. Use no other tool.",
                 "text_elements": []}
            ]})
            turn_id = turn["turn"]["id"]
            seen = False
            while True:
                frame = await self.receive()
                params = frame.get("params", {})
                if params.get("threadId") != self.thread:
                    continue
                if frame.get("method") == "item/completed" and params.get("turnId") == turn_id:
                    item = params["item"]
                    seen |= (item.get("type"), item.get("server"), item.get("tool")) == (
                        "mcpToolCall", SERVER, TOOL,
                    )
                if frame.get("method") == "turn/completed" and params["turn"]["id"] == turn_id:
                    if seen and params["turn"]["status"] == "completed" and result.exists():
                        receipt = json.loads(result.read_text())
                        if receipt["id"] == ticket:
                            return receipt["reply"]
                    return f"Codex did not verify {LABELS[operation]}."
        finally:
            request.unlink(missing_ok=True)
            result.unlink(missing_ok=True)


def publish(reply):
    print(json.dumps({"reply": reply}), flush=True)


async def run(peekaboo, playwright):
    with tempfile.TemporaryDirectory(prefix="agent-radio-", dir="/tmp") as directory:
        app = AppServer(Path(directory), peekaboo, playwright)
        async with AsyncExitStack() as stack:
            while line := await asyncio.to_thread(sys.stdin.readline):
                operation = operation_for(json.loads(line)["text"])
                if not operation:
                    publish("Try opening Calculator or DaVinci Resolve, checking Brave, or opening public LinkedIn.")
                elif operation != "linkedin" and locked():
                    publish("The Mac is locked. Unlock it to use Computer Use.")
                else:
                    async with asyncio.timeout(29):
                        if app.thread is None:
                            await stack.enter_async_context(app.connect())
                        publish(await app.run(operation))


if __name__ == "__main__":
    try:
        asyncio.run(run(*sys.argv[1:]))
    except (aiohttp.ClientError, OSError, RuntimeError, subprocess.SubprocessError, ValueError, TimeoutError):
        publish("Agent Radio could not complete the Codex Computer Use request.")
        sys.exit(1)
