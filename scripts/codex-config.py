#!/usr/bin/env python3
"""Merge codex/config.toml and mcp/servers.json into Codex's config.toml.

    codex-config.py CODEX_DIR [--check | --dry-run]

COMPONENTS (space separated) limits it to: mcp, statusline, settings. Default: all.

Edits lines in place so comments, ordering and unrelated settings survive. The result is
parsed and compared with the intended merge before anything is written; on a mismatch
nothing is touched. Exit codes: 0 up to date or written, 3 changes needed (--check).
"""

import copy
import json
import os
import re
import shutil
import sys
import time
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
# Codex rejects a server that mixes keys of the two transports.
STDIO_KEYS = ("command", "args", "env", "env_vars", "cwd")
HTTP_KEYS = ("url", "bearer_token_env_var", "http_headers", "env_http_headers",
             "http_headers_helper", "oauth", "oauth_resource", "auth")
INLINE = {("tui", "status_line_provider")}  # tables written as { ... } on one line


def codex_server(server):
    out = {k: server[k] for k in ("url", "command", "args", "env") if k in server}
    if "bearerTokenEnv" in server:
        out["bearer_token_env_var"] = server["bearerTokenEnv"]
    if "headers" in server:
        out["http_headers"] = server["headers"]
    if "headersEnv" in server:
        out["env_http_headers"] = server["headersEnv"]
    if "envVars" in server:
        out["env_vars"] = server["envVars"]
    return out


def select(template, components):
    """Split codex/config.toml into its status line and everything else."""
    out = {}
    for path, key, value in leaves(template):
        statusline = path == ("mcp_servers", "bepis-statusline") or (
            path == ("tui",) and key.startswith("status_line")
        )
        if ("statusline" if statusline else "settings") in components:
            table = out
            for part in path:
                table = table.setdefault(part, {})
            table[key] = value
    return out


def merge(base, over):
    out = dict(base)
    for key, value in over.items():
        both = isinstance(value, dict) and isinstance(out.get(key), dict)
        out[key] = merge(out[key], value) if both else value
    return out


def leaves(table, path=()):
    for key, value in table.items():
        here = (*path, key)
        if isinstance(value, dict) and here not in INLINE:
            yield from leaves(value, here)
        else:
            yield path, key, value


def toml_key(key):
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else json.dumps(key, ensure_ascii=False)


def toml(value):
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{toml_key(k)} = {toml(v)}" for k, v in value.items()) + " }"
    if isinstance(value, list):
        return "[" + ", ".join(map(toml, value)) + "]"
    return json.dumps(value, ensure_ascii=False)


def header(line):
    """('a', 'b') for a [a.b] line, else None."""
    if not re.match(r"\s*\[(?!\[)", line):
        return ("[[",) if re.match(r"\s*\[\[", line) else None
    try:
        node, path = tomllib.loads(line), []
    except tomllib.TOMLDecodeError:
        return None
    while node:
        key, node = next(iter(node.items()))
        path.append(key)
    return tuple(path)


def section(lines, table):
    """Line range of a table's own keys, or None if it has no [header]."""
    start = 0
    if table:
        start = next((i + 1 for i, line in enumerate(lines) if header(line) == table), None)
        if start is None:
            return None
    return start, next((i for i in range(start, len(lines)) if header(lines[i])), len(lines))


def find(lines, start, end, key):
    """Line range of `key = ...` within a section, or None."""
    for i in range(start, end):
        for stop in range(i + 1, end + 1):  # values may span lines
            try:
                parsed = tomllib.loads("\n".join(lines[i:stop]))
            except tomllib.TOMLDecodeError:
                if not re.match(r"\s*[\w\"'-]+\s*=", lines[i]):
                    break
                continue
            if list(parsed) == [key]:
                return i, stop
            break
    return None


def remove(lines, table, key):
    if found := section(lines, table):
        if at := find(lines, *found, key):
            del lines[slice(*at)]
    path = (*table, key)  # the key may also be a [table.key] section, with its own children
    while (i := next((i for i, line in enumerate(lines) if (header(line) or ())[:len(path)] == path), None)) is not None:
        del lines[i:next((j for j in range(i + 1, len(lines)) if header(lines[j])), len(lines))]


def assign(lines, table, key, value):
    entry = f"{toml_key(key)} = {toml(value)}"
    found = section(lines, table)
    if found is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines += [f"[{'.'.join(map(toml_key, table))}]", entry]
        return
    start, end = found
    if at := find(lines, start, end, key):
        lines[slice(*at)] = [entry]
        return
    while end > start and not lines[end - 1].strip():
        end -= 1
    lines.insert(end, entry)


def main():
    codex_dir = Path(sys.argv[1]).expanduser().absolute()
    mode = sys.argv[2] if len(sys.argv) > 2 else ""
    config = codex_dir / "config.toml"

    path_text = json.dumps(str(codex_dir), ensure_ascii=False)[1:-1]
    template = (REPO / "codex/config.toml").read_text("utf-8")
    wanted = tomllib.loads(template.replace("{{CODEX_DIR}}", path_text))
    components = os.environ.get("COMPONENTS", "mcp statusline settings").split()
    wanted = select(wanted, components)
    servers = json.loads((REPO / "mcp/servers.json").read_text("utf-8"))
    for name, server in servers.items():
        if "mcp" in components and "codex" in server.get("harnesses", ["codex"]):
            wanted.setdefault("mcp_servers", {})[name] = codex_server(server)

    text = config.read_text("utf-8") if config.exists() else ""
    current = tomllib.loads(text)
    stale = []
    for name, server in wanted.get("mcp_servers", {}).items():
        existing = current.get("mcp_servers", {}).get(name, {})
        stale += [(name, key) for key in (STDIO_KEYS if "url" in server else HTTP_KEYS) if key in existing]
    base = copy.deepcopy(current)
    for name, key in stale:
        del base["mcp_servers"][name][key]
    expected = merge(base, wanted)
    if expected == current:
        print("  ✓ config.toml (already up to date)")
        return 0

    lines = text.splitlines()
    for name, key in stale:
        if mode:
            print(f"    remove mcp_servers.{name}.{key}")
        remove(lines, ("mcp_servers", name), key)
    for table, key, value in leaves(wanted):
        node = current
        for part in table:
            node = node.get(part, {}) if isinstance(node, dict) else {}
        if not isinstance(node, dict) or node.get(key) != value:
            if mode:
                print(f"    {'.'.join((*table, key))} = {toml(value)}")
            assign(lines, table, key, value)
    result = "\n".join(lines) + "\n"
    try:
        valid = tomllib.loads(result) == expected
    except tomllib.TOMLDecodeError:
        valid = False
    if not valid:
        print(f"  ✗ can't merge into {config} safely; it was left unchanged.\n"
              "    Add the settings from codex/config.toml and mcp/servers.json by hand.", file=sys.stderr)
        return 1
    if mode == "--check":
        return 3
    if mode == "--dry-run":
        print("  [dry-run] would set the values above in config.toml")
        return 0

    codex_dir.mkdir(parents=True, exist_ok=True)
    if config.exists():
        backup = codex_dir / "backups" / f"bepis-{time.strftime('%Y%m%d-%H%M%S')}"
        backup.mkdir(parents=True, exist_ok=True)
        shutil.copy2(config, backup)
        print(f"  ! backed up config.toml to {backup}/")
    # Written in place, not replaced, so permissions and symlinks survive.
    config.write_text(result, "utf-8")
    print("  ✓ config.toml (merged)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
