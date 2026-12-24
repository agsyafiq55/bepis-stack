#!/usr/bin/env python3
"""Wrap an HTML fragment from stdin in a styled page and open it.

    render.py TITLE [--no-open] < fragment.html

Pages go to ~/.agents/diagrams/ (override with EXPLAIN_DIR). Prints the page's path.
"""

import html
import os
import re
import subprocess
import sys
import time
from pathlib import Path

PAGE = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s</title>
<style>
:root { color-scheme: light dark; --bg: #faf9f6; --fg: #22252a; --dim: #626a73; --line: #d5d3cc; --box: #fff;
  --accent: #1f6f78; --good: #2e7d4f; --bad: #b3403a; --warn: #96690a }
@media (prefers-color-scheme: dark) { :root { --bg: #16181b; --fg: #e7e5df; --dim: #9ba2aa; --line: #363a40;
  --box: #1f2226; --accent: #63b7c0; --good: #6cc08b; --bad: #e98078; --warn: #d9ab4c } }
* { box-sizing: border-box }
body { max-width: 960px; margin: 0 auto; padding: 40px 20px 64px; background: var(--bg); color: var(--fg);
  font: 16px/1.55 Charter, "Bitstream Charter", Cambria, Georgia, serif; overflow-wrap: anywhere }
h1 { font-size: 34px; line-height: 1.15; margin: 0 0 12px; text-wrap: balance }
h2 { font-size: 22px; margin: 40px 0 12px }
.lead { font-size: 20px; color: var(--dim); margin: 0 0 28px }
figure { margin: 24px 0 }
figcaption { color: var(--dim); margin-top: 8px }
pre { overflow-x: auto; padding: 16px; background: var(--box); border: 1px solid var(--line); border-radius: 6px }
pre, code { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 14px }
pre.mermaid { text-align: center }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(240px, 100%%), 1fr)); gap: 16px; margin: 24px 0 }
.card { padding: 16px; background: var(--box); border: 1px solid var(--line); border-radius: 6px }
.card > :first-child { margin-top: 0 } .card > :last-child { margin-bottom: 0 }
.good { border-color: var(--good) } .bad { border-color: var(--bad) } .warn { border-color: var(--warn) }
.bar { margin: 12px 0 }
.bar::after { content: ""; display: block; height: 12px; width: calc(var(--v) * 1%%); min-width: 2px;
  margin-top: 4px; background: var(--accent); border-radius: 2px }
table { display: block; overflow-x: auto; border-collapse: collapse; margin: 24px 0 }
th, td { text-align: left; vertical-align: top; padding: 8px 16px 8px 0; border-bottom: 1px solid var(--line) }
</style>
<h1>%(title)s</h1>
%(body)s
%(script)s</html>
"""

MERMAID = """<script type="module">
import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
const dark = matchMedia("(prefers-color-scheme: dark)").matches;
mermaid.initialize({ startOnLoad: true, theme: dark ? "dark" : "neutral" });
</script>
"""


def main():
    args = [a for a in sys.argv[1:] if a != "--no-open"]
    body = "" if sys.stdin.isatty() else sys.stdin.read().strip()
    if len(args) != 1 or not body:
        sys.exit("usage: render.py TITLE [--no-open] < fragment.html")
    title = args[0]
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "page"
    folder = Path(os.environ.get("EXPLAIN_DIR", "~/.agents/diagrams")).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{time.strftime('%Y%m%d-%H%M%S')}-{slug}.html"
    script = MERMAID if re.search(r"class=[\"']?mermaid", body) else ""
    path.write_text(PAGE % {"title": html.escape(title), "body": body, "script": script}, "utf-8")
    print(path)
    if "--no-open" not in sys.argv:
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        try:
            subprocess.Popen([opener, str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            pass  # no desktop; the path is enough


if __name__ == "__main__":
    main()
