#!/usr/bin/env bash
# Print what the current HARNESSES and COMPONENTS would install. Changes nothing.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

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

for h in $HARNESSES; do
  echo
  if [ "$h" = claude ]; then info "${C_CYAN}Claude Code${C_RESET}"; else info "${C_CYAN}Codex${C_RESET}"; fi
  if wants skills; then
    list_skills "$h" | list "Skills"
    if [ "$h" = claude ] && [ "${WITH_PLUGINS:-1}" = 1 ]; then
      awk '$1 == "plugin" { print $2 }' "$REPO_DIR/plugins/plugins.txt" | list "Plugins"
    fi
  fi
  if wants mcp; then list_mcp "$h" | list "MCP servers"; fi
  if wants statusline; then info "Status line"; info "  • model, 5-hour usage, context, weekly usage"; fi
  if wants settings; then
    info "Other settings"
    if [ "$h" = claude ]; then
      info "  • global instructions ${C_DIM}(${CLAUDE_DIR/#$HOME/~}/CLAUDE.md)${C_RESET}"
      info "  • theme, commands, agents, hooks, output styles"
    else
      info "  • global instructions ${C_DIM}(${CODEX_DIR/#$HOME/~}/AGENTS.md)${C_RESET}"
    fi
  fi
done
echo
info "${C_DIM}Existing files are backed up before they are changed.${C_RESET}"
