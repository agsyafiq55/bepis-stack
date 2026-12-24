"""Run with: python3 -m unittest discover tests"""

import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
STATUSLINE = REPO / "statusline/statusline.py"
CONFIG = REPO / "scripts/codex-config.py"


class Statusline(unittest.TestCase):
    def claude(self, data, columns=120):
        out = subprocess.run([sys.executable, STATUSLINE], input=json.dumps(data), text=True,
                             capture_output=True, check=True, env={**os.environ, "COLUMNS": str(columns)})
        return out.stdout.strip()

    def test_claude_order_and_values(self):
        line = self.claude({
            "model": {"display_name": "Opus"},
            "context_window": {"used_percentage": 70},
            "rate_limits": {"five_hour": {"used_percentage": 23.5}, "seven_day": {"used_percentage": 100}},
        })
        self.assertEqual(line, "\033[36mOpus\033[0m  \033[32m5h ██░░░░░░░░ 24%\033[0m  "
                               "\033[33mctx ███████░░░ 70%\033[0m  \033[31mwk ██████████ 100%\033[0m")

    def test_claude_before_first_response(self):
        line = self.claude({"model": {"id": "x"}, "context_window": {"used_percentage": None}})
        self.assertEqual(line.count("--"), 3)

    def codex(self, state):
        request = {"jsonrpc": "2.0", "id": 1, "method": "resources/read", "params": {
            "uri": "ui://bepis-statusline/footer", "_meta": {"com.openai/codex-statusline-state": state}}}
        out = subprocess.run([sys.executable, STATUSLINE, "--mcp"], input=json.dumps(request) + "\n",
                             text=True, capture_output=True, check=True)
        tree = json.loads(json.loads(out.stdout)["result"]["contents"][0]["text"])
        return [child["children"][0] for child in tree["children"]]

    def test_codex_matches_windows_by_duration(self):
        weekly = {"used_percent": 40, "window_minutes": 10080, "resets_at": None}
        five = {"used_percent": 120, "window_minutes": 300, "resets_at": None}
        thread = {"model": {"display_name": "GPT"}, "usage": {"context": {"used_percentage": 9}}}
        only_weekly = {"account": {"rate_limits": [{"primary_limit": weekly, "secondary_limit": None}]}, "thread": thread}
        both = {"account": {"rate_limits": [{"primary_limit": five, "secondary_limit": weekly}]}, "thread": thread}
        self.assertEqual(self.codex(only_weekly), ["GPT", "5h ░░░░░░░░░░ --", "ctx ░░░░░░░░░░ 9%", "wk ████░░░░░░ 40%"])
        self.assertEqual(self.codex(both)[1], "5h ██████████ 120%")


class CodexConfig(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.file = self.dir / "config.toml"

    def run_merge(self, *args):
        return subprocess.run([sys.executable, CONFIG, self.dir, *args], capture_output=True, text=True).returncode

    def test_creates_then_is_idempotent(self):
        self.assertEqual(self.run_merge("--check"), 3)
        self.assertFalse(self.file.exists())
        self.assertEqual(self.run_merge(), 0)
        first = self.file.read_text()
        self.assertEqual(self.run_merge("--check"), 0)
        self.assertEqual(self.run_merge(), 0)
        self.assertEqual(self.file.read_text(), first)
        args = tomllib.loads(first)["mcp_servers"]["bepis-statusline"]["args"]
        self.assertIn(f"{self.dir}/statusline/statusline.py", args)

    def test_keeps_machine_settings_and_comments(self):
        self.file.write_text(
            'model = "mine" # keep me\n\n[tui]\ntheme = "nord"\nstatus_line = [\n  "git-branch", # old\n]\n\n'
            '[mcp_servers.vercel]\nurl = "https://old.example"\nstartup_timeout_sec = 30\n\n'
            '[[skills.config]]\nname = "x"\nenabled = false\n')
        self.assertEqual(self.run_merge(), 0)
        text = self.file.read_text()
        config = tomllib.loads(text)
        self.assertIn('model = "mine" # keep me', text)
        self.assertEqual(config["tui"]["theme"], "nord")
        self.assertEqual(config["tui"]["status_line"][0], "model")
        self.assertEqual(config["mcp_servers"]["vercel"],
                         {"url": "https://mcp.vercel.com", "startup_timeout_sec": 30})
        self.assertEqual(config["skills"]["config"], [{"name": "x", "enabled": False}])
        self.assertTrue(list(self.dir.glob("backups/*/config.toml")))

    def test_components(self):
        for components, tables in (("mcp", {"mcp_servers"}), ("statusline", {"tui", "mcp_servers"}), ("skills", set())):
            with self.subTest(components):
                self.file.unlink(missing_ok=True)
                subprocess.run([sys.executable, CONFIG, self.dir], check=True, capture_output=True,
                               env={**os.environ, "COMPONENTS": components})
                config = tomllib.loads(self.file.read_text()) if self.file.exists() else {}
                self.assertEqual(set(config), tables)
                self.assertEqual("bepis-statusline" in config.get("mcp_servers", {}), components == "statusline")
                self.assertEqual("vercel" in config.get("mcp_servers", {}), components == "mcp")

    def test_leaves_file_alone_when_it_cannot_merge(self):
        original = 'tui = { theme = "nord" }\n'
        self.file.write_text(original)
        self.assertEqual(self.run_merge(), 1)
        self.assertEqual(self.file.read_text(), original)


class ClaudeMcp(unittest.TestCase):
    def test_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "mcp").mkdir()
            (Path(tmp) / "mcp/servers.json").write_text(json.dumps({
                "web": {"url": "https://a", "bearerTokenEnv": "TOK", "headersEnv": {"X-Key": "KEY"}},
                "local": {"command": "npx", "args": ["-y", "p"], "envVars": ["SECRET"]},
                "other": {"url": "https://b", "harnesses": ["codex"]},
            }))
            out = subprocess.run(["bash", "-c", f'source "{REPO}/scripts/lib.sh"; REPO_DIR="{tmp}"; claude_mcp_servers'],
                                 capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), {
            "web": {"type": "http", "url": "https://a",
                    "headers": {"X-Key": "${KEY}", "Authorization": "Bearer ${TOK}"}},
            "local": {"type": "stdio", "command": "npx", "args": ["-y", "p"], "env": {"SECRET": "${SECRET}"}},
        })


if __name__ == "__main__":
    unittest.main()
