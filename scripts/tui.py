#!/usr/bin/env python3
"""Full-screen picker for install.sh.

    tui.py OUT_FILE [HARNESSES] [COMPONENTS]

A choice passed as an argument is fixed and its page is skipped. Defaults come from the
HARNESSES and COMPONENTS environment variables. Writes the result to OUT_FILE. Exit
codes: 0 confirmed, 130 cancelled, 3 this terminal can't show it.
"""

import curses
import locale
import os
import subprocess
import sys
from pathlib import Path

PLAN = Path(__file__).resolve().parent / "plan.sh"
HARNESSES = [
    ("claude", "Claude Code", ""),
    ("codex", "Codex", ""),
    ("claude codex", "Both", ""),
]
COMPONENTS = [
    ("skills", "Skills", "my own, mirrored ones and Claude Code plugins"),
    ("mcp", "MCP servers", "external tools and data"),
    ("statusline", "Status line", "model, 5-hour usage, context, weekly usage"),
    ("settings", "Other settings", "global instructions; Claude Code theme, commands, hooks"),
]
STEPS = {"harness": "Harness", "components": "Components", "review": "Review"}
MIN_ROWS, MIN_COLS = 14, 50

UP, DOWN = (curses.KEY_UP, ord("k")), (curses.KEY_DOWN, ord("j"))
ENTER = (curses.KEY_ENTER, 10, 13)
BACK = (curses.KEY_LEFT, curses.KEY_BACKSPACE, 127, 8, 27, ord("h"))


class Cancelled(Exception):
    pass


class Picker:
    def __init__(self, screen, harnesses, components):
        self.screen = screen
        self.harness = os.environ.get("HARNESSES") or "claude codex"
        self.chosen = set((os.environ.get("COMPONENTS") or "").split()) or {c[0] for c in COMPONENTS}
        self.steps = ["review"]
        if components:
            self.chosen = set(components.split())
        else:
            self.steps.insert(0, "components")
        if harnesses:
            self.harness = harnesses
        else:
            self.steps.insert(0, "harness")
        self.dry_run = os.environ.get("DRY_RUN") == "1"

        curses.curs_set(0)
        self.accent = self.good = self.warn = curses.A_BOLD
        if curses.has_colors():
            curses.use_default_colors()
            for number, color in enumerate((curses.COLOR_CYAN, curses.COLOR_GREEN, curses.COLOR_YELLOW), 1):
                curses.init_pair(number, color, -1)
            self.accent, self.good, self.warn = (curses.color_pair(n) for n in (1, 2, 3))

    def components(self):
        return " ".join(c[0] for c in COMPONENTS if c[0] in self.chosen)

    # --- drawing ---

    def put(self, row, col, text, style=0):
        rows, cols = self.screen.getmaxyx()
        if 0 <= row < rows and col < cols - 1:
            self.screen.addnstr(row, col, text, cols - col - 1, style)

    def frame(self, step, title, keys):
        """Draw everything around the content; returns the rows content may use."""
        self.screen.erase()
        rows, _ = self.screen.getmaxyx()
        self.put(1, 2, "BEPIS-STACK", self.accent | curses.A_BOLD)
        if self.dry_run:
            self.put(1, 15, "dry run: nothing will be changed", self.warn)
        col = 2
        for number, name in enumerate(self.steps, 1):
            label = f"{number} {STEPS[name]}"
            done = self.steps.index(step) >= number
            style = self.accent | curses.A_BOLD if name == step else self.good if done else curses.A_DIM
            self.put(3, col, label, style)
            col += len(label)
            if number < len(self.steps):
                self.put(3, col, "  ›  ", curses.A_DIM)
                col += 5
        self.put(5, 2, title, curses.A_BOLD)
        self.put(rows - 2, 2, keys, curses.A_DIM)
        return 7, rows - 3

    def key(self):
        key = self.screen.getch()
        if key in (ord("q"), 3) or key == -1:
            raise Cancelled
        return key

    # --- pages: each returns +1 (next) or -1 (back) ---

    def page_harness(self, step):
        cursor = next((i for i, h in enumerate(HARNESSES) if h[0] == self.harness), 2)
        while True:
            top, _ = self.frame(step, "Which harness are you using?", "↑↓ move   enter continue   q quit")
            for i, (_, label, _) in enumerate(HARNESSES):
                self.row(top + i, i == cursor, "●" if i == cursor else "○", label, "", i == cursor)
            key = self.key()
            if key in UP:
                cursor = (cursor - 1) % len(HARNESSES)
            elif key in DOWN:
                cursor = (cursor + 1) % len(HARNESSES)
            elif key in ENTER or key == ord(" "):
                self.harness = HARNESSES[cursor][0]
                return 1

    def page_components(self, step):
        cursor, message = 0, ""
        back = "← back   " if self.steps.index(step) else ""
        while True:
            top, _ = self.frame(step, "What do you want to install?",
                                f"↑↓ move   space tick   a all   enter continue   {back}q quit")
            for i, (name, label, about) in enumerate(COMPONENTS):
                ticked = name in self.chosen
                self.row(top + i, i == cursor, "[x]" if ticked else "[ ]", label, about, ticked)
            self.put(top + len(COMPONENTS) + 1, 2, message, self.warn)
            message = ""
            key = self.key()
            if key in UP:
                cursor = (cursor - 1) % len(COMPONENTS)
            elif key in DOWN:
                cursor = (cursor + 1) % len(COMPONENTS)
            elif key == ord(" "):
                self.chosen ^= {COMPONENTS[cursor][0]}
            elif key == ord("a"):
                everything = {c[0] for c in COMPONENTS}
                self.chosen = set() if self.chosen == everything else everything
            elif key in ENTER:
                if self.chosen:
                    return 1
                message = "Pick at least one."
            elif key in BACK and back:
                return -1

    def row(self, y, focused, mark, label, about, on):
        self.put(y, 2, "›" if focused else " ", self.accent | curses.A_BOLD)
        self.put(y, 4, mark, self.good if on else curses.A_DIM)
        self.put(y, 5 + len(mark), label, self.accent | curses.A_BOLD if focused else 0)
        self.put(y, 24, about, curses.A_DIM)

    def page_review(self, step):
        env = {**os.environ, "HARNESSES": self.harness, "COMPONENTS": self.components()}
        plan = subprocess.run(["bash", str(PLAN)], env=env, check=True, text=True,
                              encoding="utf-8", capture_output=True).stdout.strip("\n").split("\n")
        back = "← back   " if self.steps.index(step) else ""
        action = "preview" if self.dry_run else "install"
        offset = 0
        while True:
            rows = self.screen.getmaxyx()[0]
            space = max(1, rows - 3 - 7)
            last = max(0, len(plan) - space)
            offset = min(offset, last)
            scroll = "↑↓ scroll   " if last else ""
            top, _ = self.frame(step, "Ready to install", f"{scroll}enter {action}   {back}q quit")
            for i, line in enumerate(plan[offset:offset + space]):
                self.plan_line(top + i, line)
            if offset < last:
                self.put(rows - 3, 2, f"↓ {last - offset} more", self.warn)
            key = self.key()
            if key in UP:
                offset = max(0, offset - 1)
            elif key in DOWN:
                offset = min(last, offset + 1)
            elif key == curses.KEY_PPAGE:
                offset = max(0, offset - space)
            elif key in (curses.KEY_NPAGE, ord(" ")):
                offset = min(last, offset + space)
            elif key in ENTER:
                return 1
            elif key in BACK and back:
                return -1

    def plan_line(self, y, line):
        text = line.strip()
        if text in ("Claude Code", "Codex"):
            self.put(y, 2, text, self.accent | curses.A_BOLD)
        elif text.startswith("•"):
            name, paren, detail = text.partition(" (")
            self.put(y, 4, name)
            self.put(y, 5 + len(name), (paren + detail).strip(), curses.A_DIM)
        elif text == "none" or text.endswith("."):
            self.put(y, 4 if text == "none" else 2, text, curses.A_DIM)
        else:
            self.put(y, 2, text)

    def run(self):
        position = 0
        while position < len(self.steps):
            step = self.steps[position]
            position += getattr(self, f"page_{step}")(step)
        return self.harness, self.components()


def main():
    out, harnesses, components = (sys.argv[1:] + ["", ""])[:3]
    locale.setlocale(locale.LC_ALL, "")
    if "utf" not in locale.getpreferredencoding(False).lower():
        return 3
    os.environ.setdefault("ESCDELAY", "25")

    def start(screen):
        rows, cols = screen.getmaxyx()
        if rows < MIN_ROWS or cols < MIN_COLS:
            return None
        return Picker(screen, harnesses, components).run()

    try:
        result = curses.wrapper(start)
    except (Cancelled, KeyboardInterrupt):
        return 130
    except curses.error:
        return 3
    if result is None:
        return 3
    Path(out).write_text(f"harnesses={result[0]}\ncomponents={result[1]}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
