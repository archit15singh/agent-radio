import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import call, Mock, patch

SOURCE = Path(__file__).resolve().parents[1] / "lib" / "agent_radio_desktop_tools.py"
SPEC = importlib.util.spec_from_file_location("desktop_tools", SOURCE)
desktop = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(desktop)


class DesktopToolsTest(unittest.TestCase):
    def test_only_scoped_utterances_select_an_operation(self):
        self.assertEqual("calculator", desktop.operation_for("Open Calculator and read the display."))
        self.assertEqual("resolve", desktop.operation_for("Open Da Vinci Resolve"))
        self.assertEqual("brave", desktop.operation_for("test Brave browser"))
        self.assertEqual("linkedin", desktop.operation_for("open public LinkedIn in Brave."))
        self.assertIsNone(desktop.operation_for("Open Calculator and then start Terminal"))
        self.assertIsNone(desktop.operation_for("Open Brave at an unapproved site"))

    def test_voice_request_is_consumed_once(self):
        with tempfile.TemporaryDirectory() as directory:
            tools = Mock(root=Path(directory))
            tools.check.return_value = "Calculator displays 5."
            (tools.root / "request.json").write_text('{"id":"test","operation":"calculator"}')
            self.assertEqual(("Calculator displays 5.", False), desktop.run_request(tools))
            self.assertEqual(("No voice operation is pending.", True), desktop.run_request(tools))
            tools.check.assert_called_once_with("calculator")
            self.assertEqual(
                {"id": "test", "reply": "Calculator displays 5.", "failed": False},
                json.loads((tools.root / "result.json").read_text()),
            )

    def test_locked_gui_stops_before_peekaboo(self):
        tools = desktop.DesktopTools(Path("."), "/missing", "")
        with patch.object(desktop, "locked", return_value=True):
            with self.assertRaisesRegex(desktop.DesktopError, "The Mac is locked"):
                tools.check("calculator")
            with self.assertRaisesRegex(desktop.DesktopError, "Set the Playwright module path"):
                tools.check("linkedin")

    def test_calculator_and_resolve_require_visible_readback(self):
        tools = desktop.DesktopTools(Path("."), "peekaboo", "")
        with patch.object(tools, "peek", side_effect=["", '  elem_8 [other] Edit field value="5"']):
            self.assertEqual("Calculator displays 5.", tools.calculator())
        with patch.object(tools, "peek", side_effect=["", "menu bar"]):
            with self.assertRaisesRegex(desktop.DesktopError, "could not verify its display"):
                tools.calculator()
        with patch.object(tools, "peek", side_effect=["", "Project Manager\nNew Project"]):
            self.assertEqual("DaVinci Resolve is open at Project Manager.", tools.resolve())

    def test_brave_click_uses_the_disposable_process_window_and_snapshot(self):
        tools = desktop.DesktopTools(Path("."), "peekaboo", "")
        windows = '{"data":{"windows":[{"window_id":42,"window_title":"Agent Radio Brave Check"}]}}'
        snapshot = "ps1_" + "a" * 32
        before = f"elem_8 [button] Confirm Brave check\nSnapshot ID: {snapshot}"
        with patch.object(tools, "peek", side_effect=[windows, before, "", "Agent Radio click confirmed"]) as peek:
            self.assertEqual("Brave clicked the test button and verified the result.", tools.brave_click(77))
        self.assertEqual(call("window", "list", "--app", "PID:77", "--json"), peek.call_args_list[0])
        self.assertEqual(call("click", "--window-id", "42", "--on", "elem_8", "--snapshot", snapshot),
                         peek.call_args_list[2])


if __name__ == "__main__":
    unittest.main()
