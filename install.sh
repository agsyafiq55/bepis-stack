#!/usr/bin/env bash
# bepis-stack installer. Asks what to install, shows a summary, then does it.
#
#   ./install.sh                             # interactive
#   ./install.sh --harness claude,codex      # skip question 1 (or: both)
#   ./install.sh --components skills,mcp     # skip question 2: skills, mcp, statusline, settings (or: all)
#   ./install.sh --yes                       # no questions; unset choices use last time's, else everything
#   ./install.sh --dry-run                   # show what would happen
#   ./install.sh --no-plugins                # skip Claude Code plugins
#
# On a fresh machine without a clone:
#   bash <(curl -fsSL https://raw.githubusercontent.com/agsyafiq55/bepis-stack/main/install.sh)
set -euo pipefail

REPO_URL="https://github.com/agsyafiq55/bepis-stack.git"
CLONE_DIR="${BEPIS_DIR:-$HOME/Projects/bepis-stack}"
ORIGINAL_ARGS=("$@")

# parse_list <option> <value> <word for everything> <allowed words>
parse_list() {
  local item out="" word
  [ "$2" = "$3" ] && { echo "$4"; return; }
  for item in ${2//,/ }; do
    case " $4 " in *" $item "*) ;; *) echo "$1: unknown value '$item' (use: $4, or $3)" >&2; return 2 ;; esac
  done
  for word in $4; do case ",$2," in *",$word,"*) out="$out $word" ;; esac; done
  [ -n "$out" ] || { echo "$1 needs a value" >&2; return 2; }
  echo $out
}

DRY_RUN=0 WITH_PLUGINS=1 ASSUME_YES=0 PICKED_HARNESSES="" PICKED_COMPONENTS=""
while [ $# -gt 0 ]; do
  case "$1" in
    --harness)    PICKED_HARNESSES="$(parse_list "$1" "${2:-}" both "claude codex")"; shift ;;
    --components) PICKED_COMPONENTS="$(parse_list "$1" "${2:-}" all "skills mcp statusline settings")"; shift ;;
    -y|--yes) ASSUME_YES=1 ;;
    --dry-run) DRY_RUN=1 ;;
    --no-plugins) WITH_PLUGINS=0 ;;
    -h|--help) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done
export DRY_RUN ASSUME_YES

# If we're not inside a clone (e.g. run via curl), clone first and re-exec.
SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd || true)"
if [ ! -f "$SELF_DIR/scripts/lib.sh" ]; then
  if [ ! -d "$CLONE_DIR/.git" ]; then
    echo "==> Cloning $REPO_URL into $CLONE_DIR"
    mkdir -p "$(dirname "$CLONE_DIR")"
    git clone "$REPO_URL" "$CLONE_DIR"
  fi
  exec "$CLONE_DIR/install.sh" ${ORIGINAL_ARGS[@]+"${ORIGINAL_ARGS[@]}"}
fi

S="$SELF_DIR/scripts"
[ -n "$PICKED_HARNESSES" ] && HARNESSES="$PICKED_HARNESSES"
[ -n "$PICKED_COMPONENTS" ] && COMPONENTS="$PICKED_COMPONENTS"
source "$S/lib.sh"

INTERACTIVE=0
if [ -t 0 ] && [ "$ASSUME_YES" = 0 ]; then INTERACTIVE=1; fi

cancel() { echo; echo "Cancelled; nothing was installed."; exit 130; }

ask_harness() {
  local reply default=3
  [ "$HARNESSES" = claude ] && default=1
  [ "$HARNESSES" = codex ] && default=2
  section "Which harness are you using?"
  info "1) Claude Code"
  info "2) Codex"
  info "3) Both"
  while true; do
    read -r -p "  Choose 1-3 [$default]: " reply || cancel
    case "${reply:-$default}" in
      1) HARNESSES="claude" ;;
      2) HARNESSES="codex" ;;
      3) HARNESSES="claude codex" ;;
      *) warn "type 1, 2 or 3"; continue ;;
    esac
    return
  done
}

ask_components() {
  local reply n picked bad i=0 word default=""
  for word in $ALL_COMPONENTS; do
    i=$((i + 1))
    if wants "$word"; then default="$default $i"; fi
  done
  default="${default# }"
  section "What do you want to install?"
  info "1) Skills"
  info "2) MCP servers"
  info "3) Status line"
  info "4) Other settings (Claude Code theme, commands, agents, hooks)"
  while true; do
    read -r -p "  Choose one or more, e.g. 1 3 [$default]: " reply || cancel
    picked="" bad=0
    reply="${reply:-$default}"
    for n in ${reply//,/ }; do case "$n" in [1-4]) ;; *) bad=1 ;; esac; done
    i=0
    for word in $ALL_COMPONENTS; do
      i=$((i + 1))
      if has_word "${reply//,/ }" "$i"; then picked="$picked $word"; fi
    done
    if [ "$bad" = 1 ] || [ -z "$picked" ]; then warn "type numbers from 1 to 4, separated by spaces"; continue; fi
    COMPONENTS="${picked# }"
    return
  done
}

list() { # list <heading>, items on stdin
  local line any=0
  info "$1"
  while IFS= read -r line; do any=1; info "  • $line"; done
  [ "$any" = 1 ] || info "  ${C_DIM}none${C_RESET}"
}

list_skills() { # list_skills <claude|codex>
  local d name repo plugin
  for d in "$REPO_DIR"/skills/own/*/; do
    [ -f "$d/SKILL.md" ] && echo "$(basename "$d") ${C_DIM}(own)${C_RESET}"
  done
  while IFS=$'\t' read -r name repo; do
    if [ "$1" = claude ] && plugin="$(plugin_providing "$name")"; then
      echo "$name ${C_DIM}(already provided by plugin $plugin, skipped)${C_RESET}"
    else
      echo "$name ${C_DIM}($repo)${C_RESET}"
    fi
  done < <(jq -r 'to_entries[] | [.key, .value.repo] | @tsv' "$REPO_DIR/skills/sources.json")
}

list_mcp() { # list_mcp <claude|codex>
  jq -r --arg h "$1" --arg dim "$C_DIM" --arg reset "$C_RESET" '
    to_entries[] | select((.value.harnesses // [$h]) | index($h))
    | "\(.key) \($dim)(\(.value.url // ([.value.command] + (.value.args // []) | join(" "))))\($reset)"
  ' "$REPO_DIR/mcp/servers.json"
}

show_plan() {
  local h
  section "Ready to install"
  for h in $HARNESSES; do
    echo
    if [ "$h" = claude ]; then info "${C_CYAN}Claude Code${C_RESET}"; else info "${C_CYAN}Codex${C_RESET}"; fi
    if wants skills; then
      list_skills "$h" | list "Skills"
      if [ "$h" = claude ] && [ "$WITH_PLUGINS" = 1 ]; then
        awk '$1 == "plugin" { print $2 }' "$REPO_DIR/plugins/plugins.txt" | list "Plugins"
      fi
    fi
    if wants mcp; then list_mcp "$h" | list "MCP servers"; fi
    if wants statusline; then info "Status line"; info "  • model, 5-hour usage, context, weekly usage"; fi
    if wants settings && [ "$h" = claude ]; then info "Other settings"; info "  • theme, commands, agents, hooks, output styles"; fi
  done
  echo
  info "${C_DIM}Existing files are backed up before they are changed.${C_RESET}"
}

if [ "$INTERACTIVE" = 1 ]; then
  if [ -z "$PICKED_HARNESSES" ]; then ask_harness; fi
  if [ -z "$PICKED_COMPONENTS" ]; then ask_components; fi
fi
if [ -z "$HARNESSES" ]; then
  err "No harness found. Choose one with --harness claude, codex or both."
  exit 2
fi
export HARNESSES COMPONENTS

bash "$S/deps.sh" tools   # the summary needs jq
show_plan
if [ "$INTERACTIVE" = 1 ] && [ "$DRY_RUN" = 0 ]; then
  echo
  confirm "Install this?" || cancel
fi

bash "$S/deps.sh" harnesses
if [ "$DRY_RUN" = 0 ]; then
  # sync.sh and doctor.sh stick to these choices from now on.
  mkdir -p "$(dirname "$SELECTION_FILE")"
  printf 'harnesses=%s\ncomponents=%s\n' "$HARNESSES" "$COMPONENTS" > "$SELECTION_FILE"
fi
export PATH="$HOME/.local/bin:$PATH"   # where the claude installer puts it
bash "$S/sync.sh"
if [ "$WITH_PLUGINS" = 1 ] && use_claude && wants skills; then bash "$S/plugins.sh"; fi
if [ "$DRY_RUN" = 1 ]; then
  echo; echo "Dry run complete; nothing was changed."
else
  bash "$S/doctor.sh"
fi
