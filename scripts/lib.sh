#!/usr/bin/env bash
# Shared helpers. Source this; don't run it.

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLAUDE_SRC="$REPO_DIR/claude"
INSTRUCTIONS="$REPO_DIR/instructions/global.md"   # becomes CLAUDE.md and AGENTS.md
CLAUDE_DIR="${CLAUDE_DIR:-$HOME/.claude}"
CODEX_DIR="${CODEX_HOME:-$HOME/.codex}"
AGENTS_SKILLS_DIR="$HOME/.agents/skills"   # where Codex looks for personal skills
DRY_RUN="${DRY_RUN:-0}"

if [ -t 1 ]; then
  C_RESET=$'\033[0m'; C_DIM=$'\033[2m'; C_RED=$'\033[31m'
  C_GREEN=$'\033[32m'; C_YELLOW=$'\033[33m'; C_CYAN=$'\033[36m'
else
  C_RESET=; C_DIM=; C_RED=; C_GREEN=; C_YELLOW=; C_CYAN=
fi

section() { printf '\n%s==> %s%s\n' "$C_CYAN" "$*" "$C_RESET"; }
info()    { printf '  %s\n' "$*"; }
ok()      { printf '  %s✓%s %s\n' "$C_GREEN" "$C_RESET" "$*"; }
warn()    { printf '  %s!%s %s\n' "$C_YELLOW" "$C_RESET" "$*"; }
err()     { printf '  %s✗%s %s\n' "$C_RED" "$C_RESET" "$*" >&2; }

# run CMD...: execute, or just print it in dry-run mode.
run() {
  if [ "$DRY_RUN" = 1 ]; then
    printf '  %s[dry-run]%s %s\n' "$C_DIM" "$C_RESET" "$*"
  else
    "$@"
  fi
}

have() { command -v "$1" >/dev/null 2>&1; }
have_python() { have python3 && python3 -c 'import tomllib' 2>/dev/null; }  # 3.11+

# What to install. In order: HARNESSES / COMPONENTS from the environment (install.sh sets
# them), what was chosen last time on this machine, then installed harnesses + everything.
SELECTION_FILE="${XDG_CONFIG_HOME:-$HOME/.config}/bepis-stack/selection"
ALL_HARNESSES="claude codex"
ALL_COMPONENTS="skills mcp statusline settings"

saved() { [ -f "$SELECTION_FILE" ] && sed -n "s/^$1=//p" "$SELECTION_FILE" || true; }
detected_harnesses() {
  local found=""
  if have claude || [ -d "$CLAUDE_DIR" ]; then found="claude"; fi
  if have codex || [ -d "$CODEX_DIR" ]; then found="$found codex"; fi
  echo $found
}
HARNESSES="${HARNESSES:-$(saved harnesses)}"
HARNESSES="${HARNESSES:-$(detected_harnesses)}"
COMPONENTS="${COMPONENTS:-$(saved components)}"
COMPONENTS="${COMPONENTS:-$ALL_COMPONENTS}"
export HARNESSES COMPONENTS

has_word() { case " $1 " in *" $2 "*) return 0 ;; *) return 1 ;; esac; }
use_claude() { has_word "$HARNESSES" claude; }
use_codex()  { has_word "$HARNESSES" codex; }
wants()      { has_word "$COMPONENTS" "$1"; }

# The parts of claude/settings.json that belong to the chosen components.
claude_settings() {
  local statusline=false settings=false
  if wants statusline; then statusline=true; fi
  if wants settings; then settings=true; fi
  jq --argjson statusline "$statusline" --argjson settings "$settings" '
    with_entries(select(if .key == "statusLine" then $statusline else $settings end))
  ' "$CLAUDE_SRC/settings.json"
}

# Every skill folder in the repo, one path per line: own, mirrored, then pinned.
skill_dirs() {
  local d
  for d in "$REPO_DIR"/skills/own/*/ "$REPO_DIR"/skills/vendor/*/ "$REPO_DIR"/skills/.cache/*/; do
    [ -f "$d/SKILL.md" ] || continue
    d="${d%/}"
    # Ignore leftover copies of skills that were unlisted or switched to/from pinned.
    case "$d" in
      */skills/own/*) ;;
      */.cache/*) jq -e --arg n "${d##*/}" '.[$n].pinned == true' "$REPO_DIR/skills/sources.json" >/dev/null || continue ;;
      *) jq -e --arg n "${d##*/}" 'has($n) and .[$n].pinned != true' "$REPO_DIR/skills/sources.json" >/dev/null || continue ;;
    esac
    printf '%s\n' "$d"
  done
}

# Prints the enabled Claude plugin that already provides mirrored skill $1, if any.
plugin_providing() {
  local id
  id="$(jq -r --arg n "$1" '.[$n].claudePlugin // empty' "$REPO_DIR/skills/sources.json")"
  [ -n "$id" ] && [ -f "$CLAUDE_DIR/settings.json" ] &&
    jq -e --arg id "$id" '.enabledPlugins[$id] == true' "$CLAUDE_DIR/settings.json" >/dev/null &&
    printf '%s' "$id"
}

# Ask a yes/no question; default no. Non-interactive => no.
confirm() {
  [ "${ASSUME_YES:-0}" = 1 ] && return 0
  [ -t 0 ] || return 1
  local reply
  read -r -p "  $1 [y/N] " reply
  [[ "$reply" =~ ^[Yy]$ ]]
}

# Entries in claude/ that get synced into ~/.claude (top level only).
managed_entries() {
  local p
  for p in "$CLAUDE_SRC"/* "$CLAUDE_SRC"/.[!.]*; do
    [ -e "$p" ] && basename "$p"
  done | sort
}

# mcp/servers.json in Claude Code's format. Secrets stay as ${VAR} references.
claude_mcp_servers() {
  jq '
    with_entries(select((.value.harnesses // ["claude"]) | index("claude")))
    | map_values(
        if .url then
          {type: "http", url}
          + ( ((.headers // {})
               + ((.headersEnv // {}) | map_values("${" + . + "}"))
               + (if .bearerTokenEnv then {Authorization: ("Bearer ${" + .bearerTokenEnv + "}")} else {} end))
              | if . == {} then {} else {headers: .} end )
        else
          {type: "stdio", command, args: (.args // []),
           env: ((.env // {}) + ((.envVars // []) | map({(.): ("${" + . + "}")}) | add // {}))}
        end)
  ' "$REPO_DIR/mcp/servers.json"
}
