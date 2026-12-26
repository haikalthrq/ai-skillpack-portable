# Portable Claude Code, Codex, OpenCode and Google Antigravity environment

Back up and restore skills, plugins, hooks, routing instructions, and MCP connections for Claude Code, Codex, OpenCode, and Google Antigravity App/IDE. The snapshot keeps customized instructions, scripts, datasets, licenses, and routing descriptions. `scripts/claude_port.py` additionally builds Claude Code and Claude app copies of the portable skills (see [Use Claude](#use-claude)).

The snapshot preserves the **44 unique active core skills** baseline and tracks optimization and plugin skills separately:

- **Core skills (44):** unchanged baseline across all four harnesses.
- **Optimization skills (1):** `filesystem-context` (verbatim upstream subtree from `Agent-Skills-for-Context-Engineering@9f062cad10b9`, auto-invocable on demand).
- **Plugin-bundled skills (9):** six Ponytail skills (`ponytail*`) plus three Context Mode helper skills (`ctx-doctor`, `ctx-stats`, `ctx-upgrade`, manual slash commands).
- **OpenCode built-in (1):** `customize-opencode`.

Totals by target: Antigravity receives **54 physical skill directories** (44 core + 1 optimization + 6 Ponytail + 3 Context Mode); Codex discovers **54 portable skills** (44 core + 1 optimization + 6 Ponytail via plugin + 3 Context Mode via plugin); OpenCode discovers **55 skill names** (54 + 1 built-in); `claude_port.py` ports **51 skills** (44 core + 1 optimization + 6 Ponytail, omitting `ctx-*` because Claude Code's native `context-mode@context-mode` plugin provides them directly). Retired `caveman`, `officecli`, and `graphify` skills remain excluded, and RTK/Headroom/Studio Lite are not installed.

## Install with an agent

Give this prompt to a coding agent with terminal and network access:

```text
Install https://github.com/haikalthrq/ai-skillpack-portable for Codex, OpenCode
and Google Antigravity
on this machine. Clone the repository, read AGENTS.md and INSTALL.md, and
complete the installation and verification. Install missing prerequisites,
MCP runtimes, Chromium and browser dependencies.
Report what passed and what remains blocked.
```

[INSTALL.md](INSTALL.md) tells the agent which commands to run and how to check the result. Account login, secret entry, hook trust and file conflicts may still need your input.

## Included versions

| Component | Version |
|---|---|
| OpenCode | 1.19.6 |
| Context Mode | **2.2.21** (tag `v2.2.21` / `3569aa29`, ELv2, requires Node.js `>=24.15.0` or isolated portable Node `24.15.0`) |
| Filesystem Context | `skills/filesystem-context` @ `9f062cad10b9` (MIT, verbatim upstream subtree only) |
| Ponytail | 5.3.3 (hooks @ `ebd8654c`), all six skills |
| ECC Universal | 2.2.3, memory code, required JS dependencies, and Antigravity/Claude hooks |
| Context7 MCP | 4.9.15 |
| Playwright MCP | 0.0.88 |
| Agent Browser | 0.45.1 |
| Agent Desktop | 1.4.1 |
| Impeccable | 3.9.1 (pinned pure-markdown workflow; v4 binary engine not used) |
| UI UX Pro Max CLI | 2.15.0 (dataset/scripts synced to `babcba75`) |

Bootstrap uses captured Ponytail files and locked/pinned npm packages (including `context-mode@2.2.21` verified against upstream `SHA256SUMS`). If the host system Node.js is older than `24.15.0`, bootstrap installs an isolated SHA-256-verified Node.js `24.15.0` runtime under `$HOME/.local/share/context-mode-portable/node/` without modifying the system Node installation. The Codex `portable` profile includes ECC Memory Vault, Context7, Playwright, Ponytail, Context Mode plugin registration (without auto-approving hook trust), and model preferences. OpenCode uses its captured configuration (with Context Mode native in-process plugin + local MCP) and a separate data directory. Restore writes Antigravity physical skills, hooks, and MCP wrappers through the same rollback journal.

### Token optimization support by platform

| Platform | Context Mode (`2.2.21`) | `filesystem-context` | Automatic activation & notes |
|---|---|---|---|
| **Claude Code** | **Native plugin + hooks + MCP** (`context-mode@context-mode` from pinned local package) | Auto-invocable skill (`~/.claude/skills/filesystem-context`) | Native `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure` hooks + concise `CLAUDE.md` rule. |
| **OpenAI Codex** | **Native plugin + hooks + MCP** (`context-mode@context-mode` local marketplace) | Auto-invocable skill (`~/.agents/skills/filesystem-context`) | Native plugin hooks (`SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`) + concise `AGENTS.md` rule. Hook trust is **never** auto-approved; review/trust in `/hooks`. |
| **OpenCode** | **Native in-process plugin + local MCP** (`opencode.jsonc`, compatible with pinned 1.19.6 & 2.x) | Auto-invocable skill (`~/.agents/skills/filesystem-context`) | Native in-process hooks (`context`, `prompt`, `execute.before`, `execute.after`, `compaction`) + concise `AGENTS.md` rule. |
| **Antigravity Desktop/IDE** | **Fallback stdio MCP + selective native `hooks.json` guard** (upstream dropped native Antigravity support in v2) | Physical directory skill (`~/.gemini/config/skills/filesystem-context`) | Workspace-aware `antigravity-mcp.mjs` exposes all 9 `ctx_*` tools; `context-mode-hook.mjs` tracks active workspace on `SessionStart` and guards >48 KB unranged `read_file` / >16 KB raw shell dumps on `PreToolUse`. Antigravity `PostToolUse` does not receive tool stdout, so post-hoc MCP response replacement is unavailable and relies on `GEMINI.md` routing + MCP tools. |

### Upgrading an existing customized machine

To add Context Mode and `filesystem-context` on a machine with existing custom configs (such as Roblox Studio MCP, custom OpenCode providers, or local skills) without overwriting unrelated settings:

```sh
python3 scripts/portable.py upgrade-context-opt           # read-only preview + conflict check
python3 scripts/portable.py upgrade-context-opt --apply   # non-destructive merge + rollback journal
```

To also install the pinned `triad-orchestrator` skill (physical copies across Antigravity, Claude Code, Codex, and `.agents/skills`), default global profile (`~/.config/triad/default.profile.json`), cross-platform `triad` CLI shim (`~/.local/bin/triad` / `triad.cmd`), and concise additive `TRIAD orchestration` global rules without touching the 44-core snapshot baseline:

```sh
python3 scripts/portable.py upgrade-triad                 # read-only preview + conflict check
python3 scripts/portable.py upgrade-triad --apply         # non-destructive merge + rollback journal
```

### Reproducible token-optimization benchmark

```sh
python3 scripts/benchmark_context_opt.py --report reports/context-optimization-benchmark.json
```

Measures exact UTF-8 context bytes, latency, validation failure recall (13/13 embedded faults across 625 terrain raycasts, ~18,000-character rail coordinates, a large Luau script, and 600 repetitive console log lines), numeric precision preservation, and zero compression overhead on simple coding tasks. Estimated tokens (`ceil(bytes/4)`) are separated from measured bytes and provider subscription quota.

Credentials, browser sessions, private projects, transcripts, memory records and trust approvals stay on the source machine. Supply `CONTEXT7_API_KEY` locally after restore.

## Manual installation

Install Git, Python 3.11+, Node.js 24.15+ (or Node.js 22+ with bootstrap's isolated portable Node 24.15.0 fallback for Context Mode) and npm. Install Codex and/or Claude Code if you want their integrations, then run:

```sh
git clone https://github.com/haikalthrq/ai-skillpack-portable.git
cd ai-skillpack-portable
python3 scripts/portable.py verify
python3 scripts/portable.py migrate
python3 scripts/portable.py migrate --apply --antigravity
```

Use `python` on Windows. Preview writes nothing to the target. Resolve reported conflicts before applying; use `--replace` only after approving the affected files. Stop configuration writers and save the restore transaction ID for rollback.

Pass `--home` for an alternate home and place `--repo` before the action when selecting another checkout. If you install Codex later, rerun `python3 scripts/bootstrap.py --apply`.

### Use Antigravity

Install the Antigravity App or IDE, then run the migration above. Current snapshots always include its target; `--antigravity` requires that target explicitly. Bootstrap also accepts `--antigravity` to check that the snapshot includes it. It does not install Antigravity itself.

Global skills live at `~/.gemini/config/skills/<skill>/SKILL.md` (54 physical directories: 44 core + 1 `filesystem-context` + 6 Ponytail + 3 Context Mode helper skills). Restore also deploys `~/.gemini/GEMINI.md` (with concise Context optimization routing), ECC Memory Vault and selective Context Mode lifecycle hooks (`~/.gemini/config/hooks.json`, `~/.gemini/config/hooks/ecc-vault-hook.mjs`, `~/.gemini/config/hooks/context-mode-hook.mjs`), portable launchers (`~/.local/share/context-mode-portable/node24-run.mjs`, `antigravity-mcp.mjs`), and a sanitized MCP template at `~/.gemini/config/portable.mcp_config.json` (merge into `~/.gemini/config/mcp_config.json` or use `portable.py upgrade-context-opt --apply` to add `context-mode` non-destructively while keeping `Roblox_Studio`, `CONTEXT7_API_KEY`, and local servers intact). Every restored skill is a physical directory, including its scripts and references. Windows Antigravity does not follow NTFS junctions/reparse points, so this target never uses junctions or symlinks on any OS. An existing linked target blocks restore; preserve it and resolve the reported path before retrying. `--replace` does not bypass this check.

Start a new Antigravity conversation after restore. It reads skill names and descriptions from frontmatter and automatically loads relevant instructions for your prompt. You can also use `/<skill-name>`. See [Google's skill documentation](https://antigravity.google/docs/skills?tab=ide). This target covers the App/IDE global directory; the separate Antigravity CLI has a different global path.

### Use Claude

Restore already gives Claude Code part of this environment: it writes `~/.claude/CLAUDE.md`, the ECC Memory Vault lifecycle hook (`~/.claude/hooks/ecc-vault-hook.mjs` + `~/.claude/portable.hooks.json` snippet for `settings.json`), a native `impeccable` copy and 18 `~/.claude/skills/<skill>` links that point at the original `~/.agents/skills/<skill>` folders. Those are the unmodified Codex/OpenCode skills.

`scripts/claude_port.py` builds Claude-compatible copies of 51 portable skills (44 core + 6 Ponytail + `filesystem-context`; `ctx-doctor`, `ctx-stats`, and `ctx-upgrade` are omitted because the native `context-mode@context-mode` Claude plugin provides them directly) straight from the snapshot. Bootstrap registers `context-mode@context-mode` natively from the pinned local package when `claude` CLI is installed. It reads only `snapshot/` and writes nothing outside the output folder:

```sh
python3 scripts/claude_port.py          # .work/claude/skills/<skill>/ for Claude Code
python3 scripts/claude_port.py --zip    # also .work/claude/upload/<skill>.zip for the Claude app
```

For Claude Code, put the folders from `.work/claude/skills/` into `~/.claude/skills/`. If a name already exists there, move it aside first: copying onto one of the restore links would write into the original skill it points to. For the Claude app, upload the zips under Settings → Capabilities → Skills, choosing only the skills you use, since many design skills overlap.

`~/.claude/skills` belongs to Claude Code. `restore` and `verify` accept copies that match this snapshot's `claude_port.py` output and leave them alone; `verify` reports how many it found as `claude_port_skills_installed`. After updating the checkout, rebuild and copy the folders again, otherwise the older copies are reported as drift.

The port moves keys Claude does not accept into `metadata`, removes angle brackets from descriptions, rewrites `~/.agents`, `~/.opencode` and `~/.config/opencode` skill paths to `~/.claude/skills`, drops Codex `agents/openai.yaml`, and adds a short Codex/OpenCode → Claude tool map to skills that still name another platform's tools. Upload zips keep only the keys the Claude app accepts; Claude Code copies keep `argument-hint` and `disable-model-invocation`, except `grill-with-docs` and `wayfinder`, which Claude may invoke automatically (`CLAUDE_AUTO_INVOKE` in the script).

Skills that call a runtime still need it: Node.js for `impeccable`, Python 3 for `ui-ux-pro-max`, the `agent-browser`/`agent-desktop` CLIs, Context7 for `context7-mcp`/`find-docs`, and `ecc-universal` for `unified-memory`/`cross-harness-handoff`. Claude cannot generate raster images, so the image-first step of `image-to-code` and both `imagegen-frontend-*` skills reports that and falls back to written specs.

### Desktop automation

Bootstrap installs the pinned Agent Desktop CLI. Put the runtime directory on PATH so Codex, OpenCode and Antigravity can call it from the shared skill. Codex and Antigravity prefer it for Windows desktop tasks and keep native browser tools for browser verification. Version 1.4.0 integrates through the CLI.

### Start Codex

Add the runtime tools to your user PATH and keep Node available in non-interactive shells:

```sh
export PATH="$HOME/.local/share/opencode-portable/tools/node_modules/.bin:$PATH"
codex -p portable
```

Persist PATH in your shell profile or Windows user environment. Set `CONTEXT7_API_KEY` through your secret manager or local environment settings. Keep its value out of Git, command arguments and shell history.

Use `-p portable` to select the restored MCP profile. Review Ponytail and Context Mode hooks in `/hooks`, trust them manually, then start a new chat. Commands include `$ponytail:ponytail-review`, `$ponytail:ponytail-help`, `$context-mode:ctx-stats`, and `$context-mode:ctx-doctor`.

Snapshot restore leaves the main Codex config alone. Bootstrap adds the local Ponytail and Context Mode marketplaces to it while preserving other entries and leaving hook trust untouched.

### Start OpenCode

```sh
python3 scripts/portable.py run -- auth login
python3 scripts/portable.py run
```

The runner uses `~/.local/share/opencode-portable/data` for this version's database and login, leaving other OpenCode databases untouched. `run --home` selects the executable and data directory; set HOME/XDG variables too when running as a different home.

OpenCode must not read `~/.claude/skills`: the Claude copies use the same names, and OpenCode then picks one of the two at random. The snapshot config leaves that path out, and `portable.py run` sets `OPENCODE_DISABLE_CLAUDE_CODE_SKILLS=1`, because OpenCode also scans the folder on its own. If you start OpenCode another way (a global install or the desktop app), set that variable in your user environment, then restart OpenCode and its background server.

Ponytail adds its rules and six `/ponytail` commands through the OpenCode 1 adapter. OpenCode 2 does not load skills through that adapter, so the config also lists `~/.local/share/ponytail/skills`. Restart an existing process to load config changes.

### Install the browser

```sh
node "$HOME/.local/share/codex-mcp/node_modules/playwright/cli.js" install chromium
# Linux only; may require administrator access.
node "$HOME/.local/share/codex-mcp/node_modules/playwright/cli.js" install-deps chromium
```

Playwright runs Chromium headless with an isolated profile. Adapt quoting to your shell.

## Verify the installation

```sh
python3 scripts/portable.py verify --home "/absolute/target/home" --native --antigravity
python3 scripts/codex_verify.py --home "/absolute/target/home"
```

Use your target's absolute path. The first command checks OpenCode discovery plus Antigravity's physical files, frontmatter and hashes. Antigravity checks also run automatically for snapshots that include it. The second checks the Codex profile, skills and MCP tools. These checks do not test live documentation queries, browser launch, provider login or Antigravity's native scanner and model routing.

Compare the snapshot ID in the [inventory](reports/inventory.json) with each integration report. Reports from earlier snapshots, including model-driven routing evidence, are historical. Right now that applies to `linux-integration.json`, `restored-routing.json` and `review-summary.json`: each names an earlier snapshot and needs a rerun on real machines to refresh. `windows-integration.json` and `inventory.json` match the current snapshot.

ECC requires the current Git root as `workspaceRoot` and binds each MCP process to one repository. Context7 uses a remote server in OpenCode and a pinned local runtime in Codex. The DCG runtime requires separate setup. Optional RINGKAS references point to `$HOME/Projects/RINGKAS`, which you must clone separately.

## Update and publish the backup

From a restored installation with portable tools on PATH:

```sh
python3 scripts/portable.py backup
python3 scripts/inventory_report.py
python3 scripts/portable.py verify
python3 -m unittest discover -s tests -v
python3 scripts/integration_test.py --native --bootstrap --report reports/linux-integration.json
python3 scripts/fetch_gitleaks.py
python3 scripts/secret_scan.py --gitleaks .work/gitleaks/gitleaks --report reports/secret-scan.json
```

Use `gitleaks.exe` on Windows. The scanner download is checksum-verified, and scans include snapshot blobs. Inspect the diff before committing or pushing.

Capture requires all three Codex MCP definitions and the local Ponytail files. It rejects unknown skill roots and missing required integrations. Identical captures keep the snapshot ID and timestamp. Backup reads source files, validates a staged snapshot, and replaces the old snapshot only after validation. It never commits or pushes.

## Rollback

```sh
python3 scripts/portable.py rollback <transaction-id>
python3 scripts/portable.py rollback <transaction-id> --apply
```

Rollback restores old files and aliases or removes newly restored content. It refuses newer edits and keeps private journals under `~/.local/state/opencode-portable/transactions/`.

Downloaded runtimes, browser caches, OS packages, Codex-generated registrations and OpenCode data are outside snapshot rollback. Check for local work before removing them.

Read [MIGRATION-BRIEF.md](MIGRATION-BRIEF.md) for the preservation contract and [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) for sources and licenses.
