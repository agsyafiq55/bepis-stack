#!/usr/bin/env bash
# Copy this repo into each harness. The repo is the source of truth; edit it, then re-run this.
#
#   claude/      → ~/.claude               statusline/ → ~/.claude and ~/.codex
#   codex/       → ~/.codex/config.toml    skills/     → ~/.claude/skills and ~/.agents/skills
#   mcp/servers.json → both, in each harness's own format
#   instructions/global.md → ~/.claude/CLAUDE.md and ~/.codex/AGENTS.md
#
# - Config files are merged: repo values win, everything else on the machine is kept.
# - Skills are replaced as whole folders, so files dropped upstream disappear too.
# - Other folders are copied over; files that exist only on the machine are left alone.
# - Anything overwritten that this script didn't install itself is backed up first.
# - Only the harnesses and components chosen in install.sh are synced. If that was never run:
#   every installed harness, and everything.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

case "${1:-}" in
  '') ;;
  --dry-run) export DRY_RUN=1 ;;
  *) echo "usage: scripts/sync.sh [--dry-run]" >&2; exit 2 ;;
esac

backup_dir="$CLAUDE_DIR/backups/bepis-$(date +%Y%m%d-%H%M%S)"
changed=0 unchanged=0

backup() { # backup <path>
  # Keep the path under $HOME so same-named files don't overwrite each other.
  local to="$backup_dir/${1#"$HOME"/}"
  run mkdir -p "$(dirname "$to")"
  run cp -a "$1" "$to"
  warn "backed up ${1/#$HOME/~} to ${to/#$HOME/~}"
}

# Replace a symlink with a real copy of what it pointed at, so nothing is lost.
materialize() { # materialize <path>
  [ -L "$1" ] || return 0
  local tmp; tmp="$(mktemp -d)"
  if [ "$DRY_RUN" = 1 ]; then
    info "${C_DIM}[dry-run] would replace symlink ${1/#$HOME/~} with a real copy${C_RESET}"
  else
    cp -aL "$1" "$tmp/x" 2>/dev/null || true
    rm "$1"
    [ -e "$tmp/x" ] && mv "$tmp/x" "$1"
    rmdir "$tmp" 2>/dev/null || rm -rf "$tmp"
  fi
}

copy_file() { # copy_file <src> <dest>
  if [ -f "$2" ] && cmp -s "$1" "$2"; then
    unchanged=$((unchanged + 1))
    return
  fi
  [ -f "$2" ] && backup "$2"
  run mkdir -p "$(dirname "$2")"
  run cp -p "$1" "$2"
  changed=$((changed + 1))
  ok "${2/#$HOME/~}"
}

merge_settings() { # merge_settings <dest>
  local dest="$1" merged
  if [ ! -f "$dest" ]; then
    if [ "$DRY_RUN" = 1 ]; then info "${C_DIM}[dry-run] would create ${dest/#$HOME/~}${C_RESET}"
    else claude_settings > "$dest"; fi
    changed=$((changed + 1)); ok "settings.json (created)"
    return
  fi
  merged="$(claude_settings | jq -s '.[0] * .[1]' "$dest" -)"
  if [ "$(jq -S . "$dest")" = "$(printf '%s' "$merged" | jq -S .)" ]; then
    unchanged=$((unchanged + 1)); ok "settings.json (already up to date)"
    return
  fi
  backup "$dest"
  if [ "$DRY_RUN" = 1 ]; then
    info "${C_DIM}[dry-run] would merge repo settings into ${dest/#$HOME/~}${C_RESET}"
  else
    printf '%s\n' "$merged" > "$dest"
  fi
  changed=$((changed + 1)); ok "settings.json (merged)"
}

MARKER=.bepis-stack   # in skill folders this script installed; holds a checksum of the contents

checksum() { # checksum <dir>
  (cd "$1" && find . -type f ! -path "./$MARKER" -exec cksum {} + | LC_ALL=C sort | cksum)
}
unedited() { # unedited <dir>: exactly what this script installed
  [ -f "$1/$MARKER" ] && [ "$(cat "$1/$MARKER")" = "$(checksum "$1")" ]
}

sync_skill() { # sync_skill <src dir> <skills dir>
  local src="$1" dest="$2/${1##*/}"
  if [ -d "$dest" ] && [ ! -L "$dest" ] && [ -f "$dest/$MARKER" ] && diff -rq -x "$MARKER" "$src" "$dest" >/dev/null; then
    unchanged=$((unchanged + 1))
    return
  fi
  if [ -L "$dest" ] || { [ -e "$dest" ] && ! unedited "$dest"; }; then backup "$dest"; fi
  run mkdir -p "$2"
  run rm -rf "$dest"
  run cp -a "$src" "$dest"
  if [ "$DRY_RUN" != 1 ]; then checksum "$dest" > "$dest/$MARKER"; fi
  changed=$((changed + 1)); ok "${dest/#$HOME/~}"
}

sync_skills() { # sync_skills <skills dir> <claude|codex>
  local src plugin
  while IFS= read -r src; do
    if [ "$2" = claude ] && plugin="$(plugin_providing "${src##*/}")"; then
      warn "skipped ${src##*/}: plugin $plugin already provides it"
      info "  to use the mirror instead: claude plugin uninstall $plugin, then sync again"
      continue
    fi
    sync_skill "$src" "$1"
  done < <(skill_dirs)
}

sync_claude_mcp() {
  local file="$HOME/.claude.json" name wanted current
  [ -n "${CLAUDE_CONFIG_DIR:-}" ] && file="$CLAUDE_CONFIG_DIR/.claude.json"
  if ! have claude; then warn "claude CLI not found, skipping MCP servers"; return; fi
  while IFS= read -r name; do
    wanted="$(claude_mcp_servers | jq -cS --arg n "$name" '.[$n]')"
    current="$( [ -f "$file" ] && jq -cS --arg n "$name" '.mcpServers[$n] // empty' "$file" || true)"
    if [ "$wanted" = "$current" ]; then unchanged=$((unchanged + 1)); continue; fi
    if [ -n "$current" ]; then
      backup "$file"
      run claude mcp remove --scope user "$name" </dev/null
    fi
    run claude mcp add-json --scope user "$name" "$wanted" </dev/null
    changed=$((changed + 1)); ok "MCP server $name"
  done < <(claude_mcp_servers | jq -r 'keys[]')
}

if wants skills && jq -e 'any(.[]; .pinned)' "$REPO_DIR/skills/sources.json" >/dev/null; then
  section "Fetching pinned skills"
  if [ "$DRY_RUN" = 1 ]; then
    info "${C_DIM}[dry-run] would download any missing pinned skills${C_RESET}"
  else
    python3 "$REPO_DIR/scripts/update-skills.py" --pinned || warn "some pinned skills could not be fetched"
  fi
fi

if use_claude; then
section "Claude Code → $CLAUDE_DIR"
run mkdir -p "$CLAUDE_DIR"
while IFS= read -r name; do
  src="$CLAUDE_SRC/$name"
  dest="$CLAUDE_DIR/$name"
  if [ "$name" = settings.json ]; then wants settings || wants statusline || continue
  else wants settings || continue; fi
  materialize "$dest"

  if [ -d "$src" ]; then
    while IFS= read -r f; do
      rel="${f#"$src"/}"
      copy_file "$f" "$dest/$rel"
    done < <(find "$src" -type f ! -name .gitkeep | sort)
    run mkdir -p "$dest"
  elif [ "$name" = "settings.json" ]; then
    merge_settings "$dest"
  else
    copy_file "$src" "$dest"
  fi
done < <(managed_entries)

# These moved out of claude/, so the loop above no longer replaces their old symlinks.
if wants statusline; then materialize "$CLAUDE_DIR/statusline"; fi
if wants skills; then materialize "$CLAUDE_DIR/skills"; fi
if wants statusline; then copy_file "$REPO_DIR/statusline/statusline.py" "$CLAUDE_DIR/statusline/statusline.py"; fi
if wants settings; then materialize "$CLAUDE_DIR/CLAUDE.md"; copy_file "$INSTRUCTIONS" "$CLAUDE_DIR/CLAUDE.md"; fi
if wants skills; then sync_skills "$CLAUDE_DIR/skills" claude; fi
if wants mcp; then sync_claude_mcp; fi
fi

if use_codex; then
  section "Codex → $CODEX_DIR"
  if wants statusline; then copy_file "$REPO_DIR/statusline/statusline.py" "$CODEX_DIR/statusline/statusline.py"; fi
  if wants settings; then materialize "$CODEX_DIR/AGENTS.md"; copy_file "$INSTRUCTIONS" "$CODEX_DIR/AGENTS.md"; fi
  if wants skills; then sync_skills "$AGENTS_SKILLS_DIR" codex; fi
  if [ "$DRY_RUN" = 1 ]; then
    python3 "$REPO_DIR/scripts/codex-config.py" "$CODEX_DIR" --dry-run || true   # it says why
  else
    python3 "$REPO_DIR/scripts/codex-config.py" "$CODEX_DIR" || true   # it says why; doctor.sh reports it
  fi
fi
if [ -z "$HARNESSES" ]; then warn "no harness found; run ./install.sh to choose one"; fi

echo
info "${C_DIM}changed: $changed, already up to date: $unchanged${C_RESET}"
