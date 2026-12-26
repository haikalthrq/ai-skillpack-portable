# Claude Code, Codex, OpenCode and Google Antigravity installation guide

Complete the installation when the user asks for it. Run the commands, check the results, and finish independent work while waiting for required user input. Keep the captured versions.

## 1. Check the machine and checkout

Identify the OS, architecture, shell, target home, installed runtimes and existing Codex/OpenCode/Antigravity config. The target is the machine running your terminal; an SSH session may target a different machine from the user's laptop. Use session context and ask only if the target is unclear.

The snapshot supports Codex, OpenCode and Antigravity App/IDE. Deploy the three skill targets unless the user narrows the request. Current migration restores all targets; `--antigravity` requires its target explicitly and does not disable the others. Install selected applications through their supported installers. Restore also retains Claude/Gemini/Cline variants and global instructions.

Clone `https://github.com/haikalthrq/ai-skillpack-portable.git` into a persistent directory. For an existing checkout, inspect its remote, branch and local changes before fetching. Fast-forward a clean checkout; preserve local work. Record the commit being installed.

Read `README.md`, this guide and the entry-point scripts. Check for active configuration writers. Keep credentials and config values out of output, and leave the user's editor, server and sessions running unless stopping them is authorized.

## 2. Install missing prerequisites

Check versions: Python 3.11+, Node.js 24.15.0+ (or Node.js 22+; bootstrap automatically downloads a SHA-256-verified isolated Node.js 24.15.0 runtime under `~/.local/share/context-mode-portable/node/` when the system Node is older than 24.15.0), npm and Git. Install Codex and/or Claude Code before migration when requested. On Windows, find a working Python launcher and resolve npm/Codex/Claude executable shims. Use `python` or `python3` as appropriate below.

Use an existing compatible runtime, a version manager, the OS package manager or official installation instructions. Prefer user-scoped installs and preserve unrelated global versions. Check that Node works in a non-interactive subprocess. Install the ECC runtime through bootstrap; leave its full skill/hook pack disabled.

If a dependency needs unavailable administrator access or OS approval, request that specific action. Continue independent work. Report the missing version and block dependent steps if you cannot install it.

## 3. Verify and preview

From the checkout:

```sh
python3 scripts/portable.py verify
python3 scripts/portable.py migrate --antigravity
```

Pass the same absolute `--home` to every target-dependent command when using an alternate home. Check the JSON: verification must pass, prerequisites must meet the version requirements, and conflicts must be empty. Preview must leave target files untouched.

For conflicting files, inspect the differences without exposing credentials. Show the user which files would change and request a replacement decision. A general install request does not authorize replacing existing user rules or config. Use `--replace` only with that approval; the restorer saves private rollback copies. Preserve symlink and path-containment checks.

Check `~/.gemini/config/skills` and its destination folders for symlinks, NTFS junctions or other reparse points. Antigravity requires physical directories, so a linked destination blocks restore even with `--replace`. Preserve the existing target and resolve that specific conflict with the user. Never copy files through the link or delete its target to make installation pass.

## 4. Apply and save the transaction ID

```sh
python3 scripts/portable.py migrate --apply --antigravity
```

Check the exit code and JSON `ok`, including bootstrap and verification results. Save the transaction ID privately and include it in the final report, even if bootstrap fails. An unchanged rerun may have no new transaction; retain the original ID.

If a download or runtime fails, repair that dependency, then rerun bootstrap and verification:

```sh
python3 scripts/bootstrap.py --apply
```

Run this again if Codex was installed after migration. Preserve installed skills; do not run upstream skill installers or `backup` during installation. If rollback is needed, preview it with the saved ID and preserve newer work and data outside snapshot rollback.

Bootstrap registers the captured Ponytail and pinned Context Mode (`2.2.21`) local marketplaces in the target Codex main config (and registers `context-mode@context-mode` in Claude Code when `claude` CLI is present), preserving other entries and **never auto-approving Codex hook trust**. MCP connections and model preferences live in `~/.codex/portable.config.toml`, selected by `codex -p portable`. Keep the user's main config and default profile intact.

For upgrading an existing customized machine without overwriting live user configs (such as Roblox Studio MCP, custom OpenCode providers, or local skills), preview and apply the additive Context Mode + `filesystem-context` installer instead of `--replace` on the full snapshot:

```sh
python3 scripts/portable.py upgrade-context-opt
python3 scripts/portable.py upgrade-context-opt --apply
```

To add global TRIAD-Orchestration support (physical `triad-orchestrator` skill copies across all four harnesses, `~/.config/triad/default.profile.json`, `~/.local/bin/triad` CLI shim, and concise additive `TRIAD orchestration` global rules) with full rollback protection:

```sh
python3 scripts/portable.py upgrade-triad
python3 scripts/portable.py upgrade-triad --apply
```

Restore deploys all 54 Antigravity skills (44 core + 1 `filesystem-context` + 6 Ponytail + 3 Context Mode helper skills) under `~/.gemini/config/skills/<skill>/SKILL.md` as physical files and directories, with scripts and references, plus `~/.gemini/GEMINI.md`, ECC Memory Vault and selective Context Mode lifecycle hooks (`~/.gemini/config/hooks.json`, `~/.gemini/config/hooks/ecc-vault-hook.mjs`, `~/.gemini/config/hooks/context-mode-hook.mjs`), portable Node 24 / Antigravity MCP launchers (`~/.local/share/context-mode-portable/`), and `~/.gemini/config/portable.mcp_config.json`. Restore also writes `~/.claude/hooks/ecc-vault-hook.mjs`, `~/.claude/portable.hooks.json`, and `~/.claude/skills/filesystem-context` for Claude Code. This rule applies on every OS; Windows Antigravity's scanner does not follow junctions/reparse points. The normal restore journal covers these copies and their rollback. Retired `caveman`, `officecli` and `graphify` content is excluded from the snapshot; existing unrelated user files are not deleted.

## 5. Set PATH, browser dependencies and credentials

Add `~/.local/share/opencode-portable/tools/node_modules/.bin` to the user PATH without duplicating entries or replacing existing profile content. Use the user's shell profile on POSIX or user environment settings on Windows. Check Node and Codex in a fresh non-interactive subprocess. Desktop applications may need restarting to pick up environment changes.

Check `agent-desktop version` from that PATH. Bootstrap installs the pinned CLI and the snapshot supplies its shared skill. For desktop interaction, run `agent-desktop status` to check the current OS and permissions.

Install Chromium from the locked Playwright package:

```sh
node "$HOME/.local/share/codex-mcp/node_modules/playwright/cli.js" install chromium
```

On Linux, install its OS libraries as needed:

```sh
node "$HOME/.local/share/codex-mcp/node_modules/playwright/cli.js" install-deps chromium
```

Adapt quoting and paths to the platform. Request missing administrator access when required. Keep the pinned Playwright version and browser sandbox settings. Browser downloads and OS packages are outside snapshot rollback.

Check for `CONTEXT7_API_KEY` without printing it. Reuse an authorized credential or ask the user to enter it through their local secret mechanism. Keep it out of public issues, Git, logs, process arguments and shell history. The portable profile forwards the environment variable; never place a literal key in that profile.

Set `OPENCODE_DISABLE_CLAUDE_CODE_SKILLS=1` in the user environment when OpenCode is started outside `portable.py run`. Without it OpenCode also scans `~/.claude/skills` and randomly loads Claude Code's copies instead of the snapshot's skills. Windows:

```powershell
[Environment]::SetEnvironmentVariable('OPENCODE_DISABLE_CLAUDE_CODE_SKILLS', '1', 'User')
```

On POSIX, export it from the shell profile. Restart OpenCode and its background server afterwards.

## 6. Verify the result

```sh
python3 scripts/portable.py verify --home "/absolute/target/home" --native --antigravity
python3 scripts/codex_verify.py --home "/absolute/target/home"
```

Replace the quoted path with the selected home. The first command checks OpenCode discovery and Antigravity's physical skill trees, required frontmatter and file hashes. The second checks the Codex profile, skills and tools from ECC, Context7 and Playwright. Run the Codex check when Codex is installed. Read expected counts from the manifest: core, built-in and plugin counts are separate.

For Antigravity, start a fresh App/IDE conversation and inspect the available skills. Names and descriptions come from `SKILL.md` frontmatter; Antigravity loads relevant instructions automatically based on the prompt. Test one relevant prompt, or invoke `/<skill-name>`, if the application is available. Physical-file validation alone does not prove its native scanner or model routing ran. The separate Antigravity CLI uses a different global directory and is outside this target. See [Google's skill documentation](https://antigravity.google/docs/skills?tab=ide).

These commands leave hook approvals, model calls, live docs queries and browser launch untested. Follow them with functional MCP checks using available tools or a local client:

- **Context Mode:** start a stdio MCP check (via `~/.local/share/context-mode-portable/antigravity-mcp.mjs` or `server.mjs`), verify 9 tools (`ctx_execute`, `ctx_batch`, `ctx_index`, `ctx_search`, `ctx_resume`, `ctx_stats`, `ctx_doctor`, `ctx_upgrade`, `ctx_purge`), execute a small calculation via `ctx_execute`, and confirm `ctx_stats` records it. Note that upstream Context Mode v2.2.21 does not natively support Antigravity (Gemini CLI extension compatibility does not apply); Antigravity runs through the tested workspace-aware stdio MCP wrapper + selective `PreToolUse` hook (`hooks.json`).
- **ECC:** start a fresh MCP process from a disposable Git repository. Initialize it, list tools, and call `memory_doctor` with `scopes: ["project"]` and that repository's absolute `workspaceRoot`. Leave the user's project and personal memory untouched. An existing process bound to another repository must stay bound there.
- **Context7:** resolve a public library and retrieve a small documentation result. Report authentication or rate-limit failures separately from server discovery. Keep the key out of logs.
- **Playwright:** launch configured headless, isolated Chromium, open a local synthetic page, inspect its snapshot, and close your session. Use the isolated profile rather than the user's browsing profile.

If this session has not loaded the new tools, test through a local MCP client or the installed runtime. If that is unavailable, mark the functional check pending. Report discovery and functional checks separately.

Use these targeted checks for installation. The maintainer integration suite tests a disposable home and is not a replacement for checking the user's installed result.

## 7. Finish required user actions

Complete automated work before requesting remaining actions. Ask only for a specific unresolved requirement:

- Provider/GitHub login requiring a browser, consent or MFA. Start the supported interactive flow. OpenCode login uses `python3 scripts/portable.py run -- auth login`; preserve other installations' auth and databases. Use Codex's provider login flow when needed.
- Secret entry through the user's local mechanism.
- Ponytail and Context Mode hook review and trust in Codex `/hooks`, followed by a fresh chat. Leave trust storage and approval checks intact (never run `context-mode setup --agents codex` automatically if you do not want `[hooks.state]` modified automatically).
- Missing administrator access or approval to replace specific conflicting files.

Keep the installation session running until its work is complete. Config presence alone does not prove credentials work.

Report the checkout commit, target home/profile, installed components, checks passed or pending, transaction ID, rollback command and remaining user actions. Distinguish installed, discovered and functionally verified components. Give `codex -p portable` and `python3 scripts/portable.py run` as launch commands for later use.
