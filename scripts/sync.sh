#!/usr/bin/env bash
# Copy this repo into each harness. The repo is the source of truth; edit it, then re-run this.
#
#   claude/      → ~/.claude               statusline/ → ~/.claude and ~/.codex
#   codex/       → ~/.codex/config.toml    skills/     → ~/.claude/skills and ~/.agents/skills
#   mcp/servers.json → both, in each harness's own format
#
# - Config files are merged: repo values win, everything else on the machine is kept.
# - Skills are replaced as whole folders, so files dropped upstream disappear too.
# - Other folders are copied over; files that exist only on the machine are left alone.
# - Anything overwritten that this script didn't install itself is backed up first.
# - A harness that isn't installed is skipped.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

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

merge_settings() { # merge_settings <src> <dest>
  local src="$1" dest="$2" merged
  if [ ! -f "$dest" ]; then
    run cp -p "$src" "$dest"
    changed=$((changed + 1)); ok "settings.json (created)"
    return
  fi
  merged="$(jq -s '.[0] * .[1]' "$dest" "$src")"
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

MARKER=.bepis-stack   # present in skill folders this script installed

sync_skill() { # sync_skill <src dir> <skills dir>
  local src="$1" dest="$2/${1##*/}"
  if [ -d "$dest" ] && [ ! -L "$dest" ] && [ -f "$dest/$MARKER" ] && diff -rq -x "$MARKER" "$src" "$dest" >/dev/null; then
    unchanged=$((unchanged + 1))
    return
  fi
  if [ -L "$dest" ] || { [ -e "$dest" ] && [ ! -f "$dest/$MARKER" ]; }; then backup "$dest"; fi
  run mkdir -p "$2"
  run rm -rf "$dest"
  run cp -a "$src" "$dest"
  run touch "$dest/$MARKER"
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

if jq -e 'any(.[]; .pinned)' "$REPO_DIR/skills/sources.json" >/dev/null; then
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
  materialize "$dest"

  if [ -d "$src" ]; then
    while IFS= read -r f; do
      rel="${f#"$src"/}"
      copy_file "$f" "$dest/$rel"
    done < <(find "$src" -type f ! -name .gitkeep | sort)
    run mkdir -p "$dest"
  elif [ "$name" = "settings.json" ]; then
    merge_settings "$src" "$dest"
  else
    copy_file "$src" "$dest"
  fi
done < <(managed_entries)

copy_file "$REPO_DIR/statusline/statusline.py" "$CLAUDE_DIR/statusline/statusline.py"
sync_skills "$CLAUDE_DIR/skills" claude
sync_claude_mcp
else
  section "Claude Code"; warn "not installed, skipping"
fi

if use_codex; then
  section "Codex → $CODEX_DIR"
  copy_file "$REPO_DIR/statusline/statusline.py" "$CODEX_DIR/statusline/statusline.py"
  sync_skills "$AGENTS_SKILLS_DIR" codex
  if [ "$DRY_RUN" = 1 ]; then
    python3 "$REPO_DIR/scripts/codex-config.py" "$CODEX_DIR" --dry-run
  else
    python3 "$REPO_DIR/scripts/codex-config.py" "$CODEX_DIR"
  fi
else
  section "Codex"; warn "not installed, skipping"
fi

echo
info "${C_DIM}changed: $changed, already up to date: $unchanged${C_RESET}"
