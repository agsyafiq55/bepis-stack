"""Run with: python3 -m unittest discover tests"""

import json
import os
import re
import shutil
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
                             capture_output=True, check=True, env={**os.environ, "COLUMNS": str(columns), "TZ": "UTC"})
        return out.stdout.strip()

    def test_claude_order_and_values(self):
        line = self.claude({
            "model": {"display_name": "Opus"},
            "context_window": {"used_percentage": 70},
            "rate_limits": {"five_hour": {"used_percentage": 23.5, "resets_at": 1767263400}, "seven_day": {"used_percentage": 100}},
        })
        self.assertIn("\033[31m━━━━━━━━━━\033[0m\033[31m 100%\033[0m", line)
        self.assertEqual(re.sub(r"\033\[\d+m", "", line),
                         "Opus   ctx ━━━━━━━─── 70%   5h ━━──────── 24% resets 10:30   wk ━━━━━━━━━━ 100%")

    def test_claude_before_first_response(self):
        line = self.claude({"model": {"id": "x"}, "context_window": {"used_percentage": None}})
        self.assertEqual(line.count("--"), 3)

    def codex(self, state):
        request = {"jsonrpc": "2.0", "id": 1, "method": "resources/read", "params": {
            "uri": "ui://bepis-statusline/footer", "_meta": {"com.openai/codex-statusline-state": state}}}
        out = subprocess.run([sys.executable, STATUSLINE, "--mcp"], input=json.dumps(request) + "\n",
                             text=True, capture_output=True, check=True, env={**os.environ, "TZ": "UTC"})
        tree = json.loads(json.loads(out.stdout)["result"]["contents"][0]["text"])
        return [child["children"][0] for child in tree["children"]]

    def test_codex_matches_windows_by_duration(self):
        weekly = {"used_percent": 40, "window_minutes": 10080, "resets_at": None}
        five = {"used_percent": 120, "window_minutes": 300, "resets_at": 1767263400}
        thread = {"model": {"display_name": "GPT"}, "usage": {"context": {"used_percentage": 9}}}
        only_weekly = {"account": {"rate_limits": [{"primary_limit": weekly, "secondary_limit": None}]}, "thread": thread}
        both = {"account": {"rate_limits": [{"primary_limit": five, "secondary_limit": weekly}]}, "thread": thread}
        self.assertEqual(self.codex(only_weekly), ["GPT", "ctx ────────── 9%", "5h ────────── --", "wk ━━━━────── 40%"])
        self.assertEqual(self.codex(both)[2], "5h ━━━━━━━━━━ 120% resets 10:30")


class ExplainVisually(unittest.TestCase):
    def render(self, title, body):
        with tempfile.TemporaryDirectory() as tmp:
            out = subprocess.run(
                [sys.executable, REPO / "skills/own/explain-visually/render.py", title, "--no-open"],
                input=body, text=True, capture_output=True, env={**os.environ, "EXPLAIN_DIR": tmp})
            return out.returncode, Path(out.stdout.strip()).read_text("utf-8") if out.stdout else ""

    def test_wraps_fragment(self):
        code, page = self.render("a < b", '<div class="bar" style="width:50%">x</div>')
        self.assertEqual(code, 0)
        self.assertIn("<h1>a &lt; b</h1>", page)
        self.assertIn('style="width:50%"', page)
        self.assertNotIn("mermaid@", page)
        self.assertIn("mermaid@", self.render("t", '<pre class="mermaid">flowchart LR</pre>')[1])

    def test_rejects_empty_page(self):
        self.assertNotEqual(self.render("t", "")[0], 0)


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

    def test_switches_transport(self):
        self.file.write_text(
            '[mcp_servers.exa]\ncommand = "npx"\nargs = [\n  "-y",\n  "x",\n]\ntool_timeout_sec = 9\n\n'
            '[mcp_servers.exa.env]\nA = "b"\n\n[tui]\ntheme = "nord"\n')
        self.assertEqual(self.run_merge(), 0)
        config = tomllib.loads(self.file.read_text())
        self.assertEqual(config["mcp_servers"]["exa"], {"url": "https://mcp.exa.ai/mcp", "tool_timeout_sec": 9})
        self.assertEqual(config["tui"]["theme"], "nord")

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


class Sandbox(unittest.TestCase):
    """A copy of the scripts with its own small skills, a throwaway home and a local upstream."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.repo = self.tmp / "repo"
        for name in ("scripts", "claude", "codex", "mcp", "statusline", "plugins", "instructions"):
            shutil.copytree(REPO / name, self.repo / name)
        shutil.copy2(REPO / "install.sh", self.repo)
        self.sources({})
        self.upstream = self.tmp / "upstream"
        self.write_skill(self.upstream / "skills/demo")
        self.git("init", "-q")
        self.git("config", "uploadpack.allowAnySHA1InWant", "true")
        self.git("config", "uploadpack.allowFilter", "true")
        self.commit()

    def write_skill(self, folder, body="v1"):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "SKILL.md").write_text(f"---\nname: demo\ndescription: d\n---\n{body}\n")

    def sources(self, sources):
        (self.repo / "skills").mkdir(exist_ok=True)
        (self.repo / "skills/sources.json").write_text(json.dumps(sources))

    def source(self, **extra):
        return {"demo": {"repo": self.upstream.as_uri(), "path": "skills/demo", **extra}}

    def git(self, *args):
        subprocess.run(["git", "-C", self.upstream, "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                       check=True, capture_output=True)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "x")

    def run_script(self, *args, check=True, path="", **env):
        clean = {k: v for k, v in os.environ.items() if k not in ("CODEX_HOME", "CLAUDE_CONFIG_DIR", "XDG_CONFIG_HOME")}
        env = {**clean, "HOME": str(self.home), "PATH": path + os.environ["PATH"], **env}
        done = subprocess.run(args, cwd=self.repo, env=env, text=True, capture_output=True, stdin=subprocess.DEVNULL)
        if check:
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done

    def update(self, *args):
        return self.run_script(sys.executable, "scripts/update-skills.py", *args)

    def sync(self, harnesses="codex", components="skills"):
        return self.run_script("bash", "scripts/sync.sh", HARNESSES=harnesses, COMPONENTS=components)

    def lock(self):
        return json.loads((self.repo / "skills/sources.lock.json").read_text())

    def test_edited_skill_is_backed_up_but_updates_are_not(self):
        mine = self.repo / "skills/own/demo"
        self.write_skill(mine)
        self.sync()
        self.write_skill(mine, "v2")
        self.sync()
        self.assertEqual(list(self.home.glob("**/backups")), [])
        installed = self.home / ".agents/skills/demo"
        (installed / "notes.md").write_text("mine")
        self.sync()
        self.assertFalse((installed / "notes.md").exists())
        self.assertEqual(len(list(self.home.glob(".claude/backups/*/.agents/skills/demo/notes.md"))), 1)

    def test_global_instructions_reach_both_harnesses(self):
        claude, codex = self.home / ".claude/CLAUDE.md", self.home / ".codex/AGENTS.md"
        self.sync("claude codex", "skills")
        self.assertFalse(claude.exists() or codex.exists())
        claude.parent.mkdir(exist_ok=True)
        claude.write_text("mine")
        self.sync("claude codex", "settings")
        wanted = (REPO / "instructions/global.md").read_text("utf-8")
        self.assertEqual([claude.read_text("utf-8"), codex.read_text("utf-8")], [wanted, wanted])
        backups = list((self.home / ".claude/backups").rglob("CLAUDE.md"))
        self.assertEqual([b.read_text() for b in backups], ["mine"])

    def test_old_symlinks_are_replaced(self):
        self.write_skill(self.repo / "skills/own/demo")
        (self.home / ".claude").mkdir()
        for name in ("skills", "statusline"):
            (self.home / ".claude" / name).symlink_to(self.tmp / "gone")
        self.sync("claude", "skills statusline")
        self.assertTrue((self.home / ".claude/statusline/statusline.py").is_file())
        self.assertTrue((self.home / ".claude/skills/demo/SKILL.md").is_file())

    def test_unmergeable_codex_config_does_not_stop_sync(self):
        (self.home / ".codex").mkdir()
        (self.home / ".codex/config.toml").write_text('tui = { theme = "nord" }\n')
        self.assertIn("changed:", self.sync(components="statusline").stdout)
        doctor = self.run_script("bash", "scripts/doctor.sh", check=False, HARNESSES="codex", COMPONENTS="statusline")
        self.assertEqual(doctor.returncode, 1)

    def test_failed_cli_install_does_not_stop_installer(self):
        tools = self.tmp / "bin"
        tools.mkdir()
        for name in ("bash", "git", "jq", "python3", "dirname", "basename", "cut", "sed", "head", "cat", "mkdir", "cp",
                     "rm", "find", "sort", "cmp", "diff", "date", "mktemp", "mv", "rmdir", "cksum", "awk", "grep"):
            (tools / name).symlink_to(shutil.which(name))
        (tools / "npm").write_text("#!/bin/sh\nexit 1\n")
        (tools / "npm").chmod(0o755)
        env = {"HOME": str(self.home), "PATH": str(tools), "LANG": "C.UTF-8"}
        done = subprocess.run(["bash", "install.sh", "--harness", "codex", "--components", "statusline", "--yes"],
                              cwd=self.repo, env=env, text=True, capture_output=True, stdin=subprocess.DEVNULL)
        self.assertIn("Codex install failed", done.stdout)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue((self.home / ".codex/config.toml").is_file())

    def test_moved_pinned_skill_can_still_be_downloaded(self):
        self.sources(self.source(pinned=True))
        self.update()
        self.git("mv", "skills/demo", "skills/moved")
        self.commit()
        self.sources({"demo": {**self.source(pinned=True)["demo"], "path": "skills/moved"}})
        self.update()
        self.assertEqual(self.lock()["demo"]["path"], "skills/moved")
        shutil.rmtree(self.repo / "skills/.cache")  # a fresh machine
        self.update("--pinned")
        self.assertTrue((self.repo / "skills/.cache/demo/SKILL.md").is_file())

    def test_unrelated_upstream_commit_keeps_lock(self):
        self.sources(self.source())
        self.update()
        before = self.lock()
        (self.upstream / "other").write_text("x")
        self.commit()
        self.assertIn("no changes", self.update().stdout)
        self.assertEqual(self.lock(), before)

    def test_pinning_and_unlisting_remove_old_copies(self):
        vendor, cache = self.repo / "skills/vendor/demo", self.repo / "skills/.cache/demo"
        self.sources(self.source())
        self.update()
        self.assertTrue(vendor.is_dir())
        self.sources({})  # not installed even before update-skills.py cleans up
        self.sync()
        self.assertFalse((self.home / ".agents/skills/demo").exists())
        self.sources(self.source(pinned=True))
        self.update()
        self.assertEqual((vendor.exists(), cache.is_dir()), (False, True))
        self.sources({})
        self.update()
        self.assertEqual((cache.exists(), self.lock()), (False, {}))


if __name__ == "__main__":
    unittest.main()
