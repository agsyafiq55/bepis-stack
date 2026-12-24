#!/usr/bin/env bash
# deps.sh tools       make sure git, jq and Python 3.11+ are available
# deps.sh harnesses   offer to install the CLIs of the chosen harnesses
set -euo pipefail
source "$(dirname "$0")/lib.sh"

if [ "${1:-}" = tools ]; then
section "Checking required tools"

pkg_install() {
  if have apt-get; then run sudo apt-get install -y "$@"
  elif have brew; then run brew install "$@"
  elif have dnf; then run sudo dnf install -y "$@"
  elif have pacman; then run sudo pacman -S --noconfirm "$@"
  else
    err "No known package manager; install manually: $*"
    return 1
  fi
}

for tool in git jq; do
  if have "$tool"; then
    ok "$tool"
  else
    warn "$tool missing, installing"
    pkg_install "$tool"
  fi
done

if have_python; then
  ok "python3 ($(python3 --version | cut -d' ' -f2))"
else
  warn "Python 3.11+ missing, installing"
  pkg_install python3
  if [ "$DRY_RUN" != 1 ] && ! have_python; then
    err "python3 is still older than 3.11; install a newer one and re-run"
    exit 1
  fi
fi

exit 0
fi

section "Harness CLIs"
if ! use_claude; then :
elif have claude; then
  ok "claude ($(claude --version 2>/dev/null | head -1))"
elif confirm "Claude Code CLI not found. Install it with the official installer?"; then
  run bash -c 'set -o pipefail; curl -fsSL https://claude.ai/install.sh | bash' ||
    warn "Claude Code install failed; plugins and MCP servers will be skipped"
  export PATH="$HOME/.local/bin:$PATH"
else
  warn "claude not installed; plugins and MCP servers will be skipped"
fi

if ! use_codex; then :
elif have codex; then
  ok "codex ($(codex --version 2>/dev/null | head -1))"
elif ! have npm; then
  warn "codex not installed (install it with: npm install -g @openai/codex)"
elif confirm "Codex CLI not found. Install it with npm?"; then
  run npm install -g @openai/codex ||
    warn "Codex install failed; its files are still set up for when you install it"
else
  warn "codex not installed; its files are still set up for when you install it"
fi
