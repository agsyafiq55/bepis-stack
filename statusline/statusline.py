#!/usr/bin/env python3
"""One status line for every harness: <model> <5h usage> <context> <weekly usage>.

    statusline.py          Claude Code: session JSON on stdin, one ANSI line on stdout
    statusline.py --mcp    Codex CLI: stdio MCP server acting as a status line provider

Every bar shows how much is *used*. Data the harness hasn't reported yet shows as "--".
"""

import json
import os
import sys

CELLS = 10
NARROW_CELLS = 5
NARROW_BELOW = 84  # columns

URI = "ui://bepis-statusline/footer"
TOOL = {
    "name": "statusline",
    "title": "bepis-stack",
    "description": "Codex footer renderer. Not useful to call as a tool.",
    "inputSchema": {"type": "object", "properties": {}},
    "annotations": {"readOnlyHint": True},
    "_meta": {
        "openai/ui": {"entrypoints": [{"type": "statusline", "resourceUri": URI}]}
    },
}
ANSI = {"cyan": 36, "green": 32, "yellow": 33, "red": 31}


def segments(model, five_hour, context, weekly, cells=CELLS):
    """The layout, as (color, text) pairs. Percentages are 0-100 or None."""
    return [("cyan", model)] + [
        bar(label, pct, cells)
        for label, pct in (("5h", five_hour), ("ctx", context), ("wk", weekly))
    ]


def bar(label, pct, cells):
    if pct is None:
        return None, f"{label} {'░' * cells} --"
    filled = min(cells, max(0, int(pct * cells / 100)))
    color = "green" if pct < 60 else "yellow" if pct < 85 else "red"
    return color, f"{label} {'█' * filled}{'░' * (cells - filled)} {pct:.0f}%"


def dig(data, *keys):
    for key in keys:
        data = data.get(key) if isinstance(data, dict) else None
    return data


# --- Claude Code ---------------------------------------------------------------


def claude_line(data, columns):
    parts = segments(
        dig(data, "model", "display_name") or dig(data, "model", "id") or "Claude",
        dig(data, "rate_limits", "five_hour", "used_percentage"),
        dig(data, "context_window", "used_percentage"),
        dig(data, "rate_limits", "seven_day", "used_percentage"),
        NARROW_CELLS if columns < NARROW_BELOW else CELLS,
    )
    return "  ".join(
        f"\033[{ANSI[color]}m{text}\033[0m" if color else f"\033[2m{text}\033[0m"
        for color, text in parts
    )


# --- Codex CLI -----------------------------------------------------------------


def codex_tree(state):
    # Plans differ in which windows they have, so match on duration, not position.
    windows = {}
    for limit in dig(state, "account", "rate_limits") or []:
        for slot, minutes in (("primary_limit", 300), ("secondary_limit", 10080)):
            window = limit.get(slot)
            if window:
                key = window.get("window_minutes") or minutes
                windows.setdefault(key, window.get("used_percent"))
    parts = segments(
        dig(state, "thread", "model", "display_name") or "Codex",
        windows.get(300),
        dig(state, "thread", "usage", "context", "used_percentage"),
        windows.get(10080),
    )
    return {
        "type": "row",
        "props": {"gap": 2, "rowGap": 0, "wrap": "wrap"},
        "children": [
            {"type": "text", "props": {"color": color} if color else {}, "children": [text]}
            for color, text in parts
        ],
    }


def respond(method, params):
    if method == "initialize":
        return {
            "protocolVersion": "2025-06-18",
            "capabilities": {"tools": {}, "resources": {}},
            "serverInfo": {"name": "bepis-statusline", "version": "1.0"},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [TOOL]}
    if method == "tools/call":
        return {"content": [{"type": "text", "text": "This only renders the footer."}]}
    if method == "resources/list":
        return {"resources": [{"name": "footer", "uri": URI, "mimeType": "application/json"}]}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read":
        if params.get("uri") != URI:
            raise ValueError("unknown resource")
        state = dig(params, "_meta", "com.openai/codex-statusline-state") or {}
        text = json.dumps(codex_tree(state), ensure_ascii=False)
        return {"contents": [{"uri": URI, "mimeType": "application/json", "text": text}]}
    raise KeyError(method)


def serve():
    for line in sys.stdin.buffer:
        reply = {"jsonrpc": "2.0", "id": None}
        try:
            request = json.loads(line)
            if "id" not in request:
                continue
            reply["id"] = request["id"]
            reply["result"] = respond(request["method"], request.get("params") or {})
        except json.JSONDecodeError:
            reply["error"] = {"code": -32700, "message": "Parse error"}
        except KeyError:
            reply["error"] = {"code": -32601, "message": "Method not found"}
        except (TypeError, ValueError, AttributeError):
            reply["error"] = {"code": -32602, "message": "Invalid parameters"}
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    if "--mcp" in sys.argv[1:]:
        serve()
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(claude_line(json.load(sys.stdin), int(os.environ.get("COLUMNS") or 120)))
