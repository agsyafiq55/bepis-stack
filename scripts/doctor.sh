#!/usr/bin/env bash
# Check that each installed harness has what the repo defines and the status line renders.
set -uo pipefail
source "$(dirname "$0")/lib.sh"

problems=0

fail() { err "$1"; problems=$((problems + 1)); }

check_file() { # check_file <src> <dest>
  if cmp -s "$1" "$2"; then ok "${2/#$HOME/~}"; else fail "${2/#$HOME/~} is missing or differs (run scripts/sync.sh)"; fi
}

check_skills() { # check_skills <skills dir> <claude|codex>
  local src name plugin
  while IFS= read -r src; do
    name="${src##*/}"
    if [ "$2" = claude ] && plugin="$(plugin_providing "$name")"; then ok "skill $name (from plugin $plugin)"
    elif diff -rq -x .bepis-stack "$src" "$1/$name" >/dev/null 2>&1; then ok "skill $name"
    else fail "skill $name is missing or differs (run scripts/sync.sh)"; fi
  done < <(skill_dirs)
}

if wants skills; then
section "Pinned skills"
while IFS= read -r name; do
  if [ "$(cat "$REPO_DIR/skills/.cache/$name.commit" 2>/dev/null)" = "$(jq -r --arg n "$name" '.[$n].commit' "$REPO_DIR/skills/sources.lock.json")" ]; then
    ok "$name"
  else
    fail "$name isn't downloaded at its locked commit (run scripts/sync.sh)"
  fi
done < <(jq -r 'to_entries[] | select(.value.pinned) | .key' "$REPO_DIR/skills/sources.json")
fi

if use_claude; then
section "Claude Code ($CLAUDE_DIR)"
while IFS= read -r name; do
  src="$CLAUDE_SRC/$name"
  dest="$CLAUDE_DIR/$name"
  if [ "$name" = settings.json ]; then wants settings || wants statusline || continue
  else wants settings || continue; fi

  if [ -L "$dest" ]; then
    err "$name is still a symlink (run scripts/sync.sh to replace it with a copy)"
    problems=$((problems + 1))
  elif [ -d "$src" ]; then
    bad=0
    while IFS= read -r f; do
      rel="${f#"$src"/}"
      if ! cmp -s "$f" "$dest/$rel"; then
        err "$name/$rel is missing or differs (run scripts/sync.sh)"
        bad=1
      fi
    done < <(find "$src" -type f ! -name .gitkeep)
    [ "$bad" = 0 ] && ok "$name/" || problems=$((problems + 1))
  elif [ "$name" = "settings.json" ]; then
    if [ -f "$dest" ] && claude_settings | jq -e --slurpfile b "$dest" \
         '. | to_entries | all(.[]; $b[0][.key] == .value)' >/dev/null 2>&1; then
      ok "$name (repo values present)"
    else
      err "$name is missing repo values (run scripts/sync.sh)"
      problems=$((problems + 1))
    fi
  elif cmp -s "$src" "$dest"; then
    ok "$name"
  else
    err "$name is missing or differs (run scripts/sync.sh)"
    problems=$((problems + 1))
  fi
done < <(managed_entries)

if wants statusline; then check_file "$REPO_DIR/statusline/statusline.py" "$CLAUDE_DIR/statusline/statusline.py"; fi
if wants settings; then check_file "$INSTRUCTIONS" "$CLAUDE_DIR/CLAUDE.md"; fi
if wants skills; then check_skills "$CLAUDE_DIR/skills" claude; fi
if wants mcp; then
claude_json="$HOME/.claude.json"
[ -n "${CLAUDE_CONFIG_DIR:-}" ] && claude_json="$CLAUDE_CONFIG_DIR/.claude.json"
while IFS= read -r name; do
  if [ "$(claude_mcp_servers | jq -cS --arg n "$name" '.[$n]')" = "$(jq -cS --arg n "$name" '.mcpServers[$n]' "$claude_json" 2>/dev/null)" ]; then
    ok "MCP server $name"
  else
    fail "MCP server $name is missing or differs (run scripts/sync.sh)"
  fi
done < <(claude_mcp_servers | jq -r 'keys[]')
fi
fi

if use_codex; then
  section "Codex ($CODEX_DIR)"
  if wants statusline; then check_file "$REPO_DIR/statusline/statusline.py" "$CODEX_DIR/statusline/statusline.py"; fi
  if wants settings; then check_file "$INSTRUCTIONS" "$CODEX_DIR/AGENTS.md"; fi
  if wants skills; then check_skills "$AGENTS_SKILLS_DIR" codex; fi
  if python3 "$REPO_DIR/scripts/codex-config.py" "$CODEX_DIR" --check; then :; else
    fail "config.toml is missing repo values (run scripts/sync.sh)"
  fi
fi

section "Tools"
if have_python; then ok "python3"; else fail "python3 3.11+ not found"; fi
if use_claude && ! have claude; then warn "claude not installed"; fi
if use_codex && ! have codex; then warn "codex not installed"; fi
for tool in git jq; do
  if have "$tool"; then ok "$tool"; else err "$tool not found"; problems=$((problems + 1)); fi
done

if wants statusline; then
section "Status line"
claude_sample='{"model":{"display_name":"Test Model"},"context_window":{"used_percentage":42},"rate_limits":{"five_hour":{"used_percentage":23.5},"seven_day":{"used_percentage":88}}}'
codex_sample='{"jsonrpc":"2.0","id":1,"method":"resources/read","params":{"uri":"ui://bepis-statusline/footer"}}'
script="$REPO_DIR/statusline/statusline.py"
if out="$(python3 "$script" <<<"$claude_sample" 2>&1)" && [ -n "$out" ]; then ok "Claude Code: $out"; else fail "Claude Code: $out"; fi
if out="$(python3 "$script" --mcp <<<"$codex_sample" 2>&1)" && jq -e .result <<<"$out" >/dev/null 2>&1; then ok "Codex provider responds"; else fail "Codex provider: $out"; fi
fi

echo
if [ "$problems" -eq 0 ]; then
  printf '%sAll good.%s\n' "$C_GREEN" "$C_RESET"
else
  printf '%s%d problem(s) found.%s\n' "$C_RED" "$problems" "$C_RESET"
  exit 1
fi
