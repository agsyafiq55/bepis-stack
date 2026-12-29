```
██████╗ ███████╗██████╗ ██╗███████╗       ███████╗████████╗ █████╗  ██████╗██╗  ██╗
██╔══██╗██╔════╝██╔══██╗██║██╔════╝       ██╔════╝╚══██╔══╝██╔══██╗██╔════╝██║ ██╔╝
██████╔╝█████╗  ██████╔╝██║███████╗█████╗ ███████╗   ██║   ███████║██║     █████╔╝
██╔══██╗██╔══╝  ██╔═══╝ ██║╚════██║╚════╝ ╚════██║   ██║   ██╔══██║██║     ██╔═██╗
██████╔╝███████╗██║     ██║███████║       ███████║   ██║   ██║  ██║╚██████╗██║  ██╗
╚═════╝ ╚══════╝╚═╝     ╚═╝╚══════╝       ╚══════╝   ╚═╝   ╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝
```

My setup for the coding harnesses I use, currently **Claude Code** and **Codex CLI**: skills, MCP servers, status line and settings. One command sets up a new machine.

## Quickstart

```bash
git clone https://github.com/agsyafiq55/bepis-stack.git ~/Projects/bepis-stack
cd ~/Projects/bepis-stack
./install.sh
```

Or without cloning first (it clones to `~/Projects/bepis-stack`, override with `BEPIS_DIR`):

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/agsyafiq55/bepis-stack/main/install.sh)
```

The installer opens a full-screen picker: choose your harness, choose what to install, then review the exact skills and MCP servers before anything happens. Move with the arrow keys, tick with Space, continue with Enter, go back with ←. Your choices are saved in `~/.config/bepis-stack/selection`, and `scripts/sync.sh` and `scripts/doctor.sh` stick to them. Run `./install.sh` again to change them; unpicking something stops updating it but doesn't uninstall it.

To skip the questions:

```bash
./install.sh --harness codex --components skills,mcp --yes
```

| Flag | Values |
|---|---|
| `--harness` | `claude`, `codex`, `both` |
| `--components` | `skills`, `mcp`, `statusline`, `settings` (global instructions; Claude Code theme, commands, agents, hooks), `all` |
| `--yes` | don't ask anything, including before installing a missing harness CLI |
| `--plain` | numbered questions instead of the full-screen picker (used automatically if the terminal can't show it) |
| `--dry-run` | show what would happen |
| `--no-plugins` | skip Claude Code plugins, which otherwise come with skills |

Needs Python 3.11+.

## Layout

```
skills/
  own/<name>/            skills I wrote
  vendor/<name>/         mirrors of other people's skills (don't edit)
  sources.json           where each mirror comes from
  sources.lock.json      the exact upstream commit of each mirror
mcp/servers.json         MCP servers, one list for every harness
statusline/statusline.py one status line for every harness
instructions/global.md   standing rules for every session, one file for every harness
claude/                  Claude Code only: settings, themes, agents, commands, hooks, output styles
codex/config.toml        Codex only: settings
plugins/plugins.txt      Claude Code plugins
scripts/                 sync.sh, update-skills.py, doctor.sh, ...
```

**This repo is the source of truth.** Change things here, then run `scripts/sync.sh`:

| | Claude Code | Codex |
|---|---|---|
| Skills | `~/.claude/skills/` | `~/.agents/skills/` |
| MCP servers | user scope, via `claude mcp` | `~/.codex/config.toml` |
| Status line | `~/.claude/statusline/` | `~/.codex/statusline/` |
| Global instructions | `~/.claude/CLAUDE.md` | `~/.codex/AGENTS.md` |
| Settings | merged into `~/.claude/settings.json` | merged into `~/.codex/config.toml` |

In merged files repo values win and everything else on the machine is kept. Anything overwritten that sync didn't install itself is backed up to `~/.claude/backups/` or `~/.codex/backups/`. Removing something from the repo doesn't uninstall it. Skills are replaced as whole folders, so edit them here; if you edited an installed copy, it's backed up first.

Run `scripts/doctor.sh` to check that a machine matches the repo.

## Skills

| Skill | What it does | How to use it |
|---|---|---|
| `i-have-adhd` | answers lead with the next action, in short numbered steps | a short version is always on through the global instructions; type `/i-have-adhd` (Codex: `$i-have-adhd`) for the full rules |
| `explain-visually` | one-page visual explanations in the browser, using few tokens | ask to visualise, diagram or "show me" something |
| `bepis-theme` | my colour theme, light and dark, with rules for using it | picked up automatically, or say "use my theme" |
| `frontend-design`, `design-taste-frontend` | better-looking UI and websites | picked up automatically |
| `herdr` | lets agents control [herdr](https://herdr.dev) panes, tabs and other agents | start the agent inside herdr, then mention herdr in your request |

`explain-visually` keeps the agent's part small: it writes only the content, and a script adds the styling. Pages are saved in `~/.agents/diagrams/`. Diagrams load Mermaid from a CDN, so they need internet.

**My own:** create `skills/own/<name>/SKILL.md` and sync.

**Someone else's:** add it to `skills/sources.json`, run `scripts/update-skills.py <name>`, then sync. The key must match the `name:` in its `SKILL.md`.

```json
"frontend-design": {
  "repo": "anthropics/claude-plugins-official",
  "path": "plugins/frontend-design/skills/frontend-design"
}
```

| Optional field | Meaning |
|---|---|
| `ref` | branch or tag to follow (default: the repo's default branch) |
| `pinned` | `true` for big skills: commit only the upstream commit id, and download the files on sync |
| `claudePlugin` | plugin that ships the same skill; if it's enabled, Claude Code's copy is skipped |

**Staying up to date:** every Monday a GitHub Action checks upstream and opens a PR with the changes. Read the diff before merging, since skills are instructions the agents follow. It needs *Settings → Actions → General → Allow GitHub Actions to create and approve pull requests*. To update by hand, run `scripts/update-skills.py`.

To customise a mirrored skill, copy it to `skills/own/` under a new name; edits in `vendor/` are overwritten.

## Claude Code themes

`claude/themes/` has `bepis-dark` and `bepis-light`, made from the `bepis-theme` colours. Sync installs both and picks the dark one. Type `/theme` in Claude Code to switch, but the next sync sets it back to dark.

Themes can't change the colours of code in diffs, so `claude/settings.json` turns those off and the code is plain text.

The matching kitty colours are in my `dotfiles` repo.

## Global instructions

`instructions/global.md` holds my preferences: how agents should write, work, check and use git. Harnesses load it in every session, so keep it short, and keep private details out because this repo is public. A project's own `CLAUDE.md` or `AGENTS.md` adds to it. It's guidance, not enforcement.

Sync replaces the whole installed file, backing up the old one, so make changes here.

## MCP servers

**Playwright** lets agents open the app they're building, click through it and take screenshots to check their own work. It needs Node.js 20+ and Google Chrome. It runs without a window and starts each session logged out; remove `--headless` in `mcp/servers.json` to watch it. Screenshots go to `/tmp/playwright-mcp`.

Add to `mcp/servers.json` and sync. This repo is public, so **never put secrets in it**; name environment variables instead.

```json
"remote-example": { "url": "https://example.com/mcp", "bearerTokenEnv": "EXAMPLE_TOKEN" },
"local-example":  { "command": "npx", "args": ["-y", "some-mcp"], "envVars": ["SOME_API_KEY"] }
```

Also available: `headersEnv` (header → variable name), `headers` and `env` (plain, non-secret values), and `harnesses` (e.g. `["codex"]`; default is all). For servers that use OAuth, sign in once per machine: `/mcp` in Claude Code, `codex mcp login <name>` for Codex.

Vercel, Exa and Excalidraw are Codex-only here because Claude Code already gets them from my claude.ai account.

## Status line

```
Opus 5.6   ctx ████░░░░░░ 42%   5h ██░░░░░░░░ 24% ⟳ 18:30   wk ████████░░ 88%
```

Model, context window, 5-hour usage and when it resets (`⟳`, local time), weekly usage. Bars show how much is **used**: red from 85%, plain text below that, with labels and the reset time in grey. `--` means the harness hasn't reported it, which is normal until the first response, or if the plan has no such limit.

Codex can't run a status line command, so there the same script runs as a small local MCP server that Codex asks for its footer (0.180+). `/statusline` switches it off.

## Tests

```bash
python3 -m unittest discover tests
```

GitHub Actions runs these on every pull request and every push to `main`, on Python 3.11 and 3.14, and checks the shell scripts with ShellCheck.
