# Context Mode & Filesystem Context Verification Report

Date: 2026-12-18
Branch: `feat/context-mode-filesystem-context`
Snapshot ID: `ba204e74fcfb49fbaaacb938e7b4c31973836a8fd0acafde9dc04f93b3dab280`
Host Environment: Windows 11, Python `3.14.6`, Node.js `v24.22.3` (`>= 24.15.0` satisfied via system Node; isolated portable Node `24.15.0` downloader built in for older hosts), Git `2.55.0`.

## 1. Pinned Upstream Sources & Inventory Categories

| Component | Repository | Pinned Version / Commit | Verification / Integrity | License |
|---|---|---|---|---|
| `context-mode` | `https://github.com/mksglu/context-mode` | `2.2.21` (tag `v2.2.21`, commit `3569aa297b9d09cebb5c5597d2105301771a5017`, bundle build SHA `b149b2aded091deddcdff8f1a926ebaa58d45beb`) | npm integrity `sha512-yRYf8ME0gXKamwHxOdRZiFvcA1x7dbvqEvx+c3WalYoE7yYTRbPC6Bmw1IhDS15Gh5Ikd0Oy0Y4uB/BGT8l8JQ==`; upstream `SHA256SUMS` verified in bootstrap & verify | Elastic License 2.0 (`licenses/context-mode-ELv2.txt`) |
| `filesystem-context` | `https://github.com/muratcankoylan/Agent-Skills-for-Context-Engineering` (`skills/filesystem-context` subtree only) | commit `9f062cad10b9d2d46c0aa4206b025be6bb5a85b1` | Verbatim upstream files (`SKILL.md`, `references/context-offloading.md`, `scripts/filesystem_context.py`) + upstream MIT license; no other skills from upstream installed | MIT (`licenses/filesystem-context-MIT.txt`) |
| `opencode-ai` (pinned runtime) | npm `opencode-ai` | `1.19.6` (preserved repo pin; live host global CLI is `2.4.2`) | Verified in disposable-HOME integration test (`1.19.6`) and live host (`2.4.2`) | MIT |

Inventory breakdown in `snapshot/manifest.json` and `reports/inventory.json`:
- **Core skills baseline (preserved):** `44`
- **Optimization skills (new separate category):** `1` (`filesystem-context`)
- **Plugin-bundled skills (separate categories):** `9` (`6` Ponytail + `3` Context Mode: `ctx-doctor`, `ctx-stats`, `ctx-upgrade`)
- **Portable skills total (Antigravity physical & Codex):** `54` (`44 + 1 + 6 + 3`), zero symlinks/junctions in Antigravity
- **OpenCode discovery total:** `55` (`54` portable + `1` OpenCode built-in `skill-creator`)
- **Claude Code port total:** `51` (`44` core + `1` `filesystem-context` + `6` Ponytail; `ctx-{doctor,stats,upgrade}` excluded from `~/.claude/skills` because the native `context-mode@context-mode` Claude Code plugin provides them without duplication)

## 2. Verification Matrix (Installed vs Detected vs Functionally Tested vs Unverified)

| Platform | Native vs Fallback | Installed (Live Host) | Detected | Functionally Tested | Automatic Activation (Zero Tool/Skill Name in Prompt) | Unverified / Remaining Limit |
|---|---|---|---|---|---|---|
| **Claude Code** (`2.1.322`) | Native plugin (`context-mode@context-mode`) + native hooks + `CLAUDE.md` rule + `~/.claude/skills/filesystem-context` | Yes (via `upgrade-context-opt --apply`) | Yes (`context-mode doctor --agents claude-code` = `PASS`: parse, list, copy, mcp, hook, hook-registered, hook-enabled, hook-runs, skills) | Yes: disposable-HOME plugin registration + live `claude -p` init connected `plugin:context-mode:context-mode:connected`, fired `SessionStart` (`outcome: success`) & `UserPromptSubmit` -> wrote 2 `prompt` rows in `~/.context-mode/projects/acce41c899430882/context.db` | Hooks & plugin startup proven automatically on fresh session | Full live Claude LLM tool-call turn (including `filesystem-context` auto-invocation by Claude model) blocked solely by expired local Claude OAuth token (`Failed to authenticate: OAuth session expired`) — requires user re-login (`claude auth login`) |
| **OpenAI Codex** (`0.170.0`) | Native local marketplace plugin (`context-mode@context-mode`, includes MCP without duplicate `[mcp_servers.context-mode]`) + `AGENTS.md` rule + `~/.agents/skills/filesystem-context` | Yes (via `upgrade-context-opt --apply`; `[hooks.state]` untouched, 4/4 plugin hooks kept `untrusted`) | Yes (`codex plugin list --json --marketplace context-mode`, `codex mcp get context-mode --json`, 54/54 portable skills in disposable-HOME `codex_verify.py`) | Yes: disposable-HOME Codex app-server verified 4 MCPs (`ecc-memory-vault`: 4, `context7`: 2, `playwright`: 25, `context-mode`: 9) with `hook_trust_granted: false` | **Proven end-to-end:** fresh `codex exec` auto-called `mcp:context-mode:ctx_execute` (3 SQLite events in `0035241d619861ac/context.db`, 4/4 terrain faults exact); fresh planning prompt auto-activated `filesystem-context`; simple `helper.lua` prompt bypassed Context Mode (`context_mode_activated: false`) | Codex plugin hooks remain `untrusted` by design (never auto-approved); user must review and approve via `/hooks` in Codex if hook interception is desired |
| **OpenCode** (pinned `1.19.6` & live `2.4.2`) | Official in-process plugin (`opencode/plugin.js`, supports both OpenCode 1.x `server()` and 2.x `setup()`) + `mcp.context-mode` (via portable `node24-run.mjs`) + `ctx-*` skills + `AGENTS.md` rule + `filesystem-context` skill | Yes (additive merge into `~/.config/opencode/opencode.jsonc` preserving all existing providers, keys, models, and MCPs) | Yes: `1.19.6` discovered 55/55 exact skills in disposable-HOME; live `2.4.2` logged `mcp connected server=context-mode tools=9` & `loading plugin ... context-mode/opencode/plugin.js` | Yes: disposable-HOME `1.19.6` native discovery + `context-mode@2.2.21` stdio MCP + live `2.4.2` end-to-end execution | **Proven end-to-end on live 2.4.2:** fresh session auto-loaded plugin hooks (`9` SQLite events in `9755ba1aa2ab4111/context.db`: `prompt`, `cmd`/`Bash`, `cost`); planning prompt auto-invoked `skill({"id": "filesystem-context"})`; simple `helper.lua` prompt used 1 direct `read` with zero extra processing | `context-mode doctor --agents opencode` flags string-equality warning on custom `node24-run.mjs` wrapper + POSIX slashes (intentional portable adaptation for Node < 24.15.0 hosts; verified working at runtime) |
| **Google Antigravity Desktop/App & IDE** | Fallback architecture (upstream `context-mode` v2.2.21 explicitly lists `antigravity` in `UNSUPPORTED_HOSTS`; Gemini CLI manifest fails with `NO_PROJECT`): workspace-aware stdio MCP (`antigravity-mcp.mjs`, 9 tools) + selective native `~/.gemini/config/hooks.json` (`SessionStart` + `PreToolUse` guard `context-mode-hook.mjs`) + physical `~/.gemini/config/skills/filesystem-context` & `ctx-*` + concise `~/.gemini/GEMINI.md` routing rule | Yes (physical directories only: 56 total live skills, `0` symlinks/junctions; preserves `Roblox_Studio`, `ecc-memory-vault`, `context7`, `playwright`, `libreterrain`, `rea`, `aisubs-image-fallback`) | Yes: live Antigravity runtime surfaced `context-mode` (9 lazy MCP tools), `filesystem-context` skill (progressive disclosure), and `# Context optimization` user rule | Yes: live Antigravity `call_mcp_tool(context-mode, ctx_execute)` returned `antigravity-live-ctx-execute-ok 625`; `context-mode-hook.mjs` verified selectively blocking >48 KB unranged reads & >16 KB unbounded dumps while allowing ranged/small/simple commands | Live Antigravity host loaded MCP, physical skill, and global routing rule; `ctx_execute` succeeded without `NO_PROJECT` | Antigravity `PostToolUse` hooks do not receive tool stdout/result body (host API limit), so post-hoc MCP response replacement cannot be enforced by hook and relies on routing rules + proactive `ctx_*` / `PreToolUse` guard; new IDE/Desktop windows pick up updated `hooks.json` on fresh session start |

## 3. Repository Test Suites & Security Scans

1. **Unit & Regression Tests (`python -m unittest discover -s tests -v`):**
   - `71` tests ran, `OK (skipped=1)` (1 POSIX permission mode check skipped on Windows).
   - Includes `10` new regression tests in `tests/test_context_optimization.py` covering inventory category preservation (44 core + 1 optimization + 6 Ponytail + 3 Context Mode), Node version comparison, selective fail-open Antigravity hook behavior, progressive `filesystem-context` metadata, Codex no-duplicate-MCP & no-hook-trust guarantee, additive upgrade conflict refusal, idempotence, and rollback.
2. **Disposable-HOME Windows Full Integration Test (`reports/windows-integration.json`):**
   - Command: `python scripts/integration_test.py --native --bootstrap --report reports/windows-integration.json`
   - Result: `ok: true`, **18/18 checks passed** (clean restore, Antigravity 54/54 physical skills & frontmatter, `filesystem_context.py`, `context-mode-hook.mjs`, `context-mode@2.2.21` stdio MCP, Claude plugin registration, pinned `opencode 1.19.6` 55/55 native discovery, Codex 54/54 skills + 4 MCPs with `hook_trust_granted: false`, idempotent backup recapture, and full rollback idempotence).
3. **Snapshot Verification (`python scripts/portable.py verify`):**
   - Result: `ok: true`, `1414` files, `39` aliases, `55` expected OpenCode skills, `932` unique blobs, `0` errors.
4. **Secret Scanning (`reports/secret-scan.json`):**
   - Pinned Gitleaks `8.30.1` + repository custom scanner across working tree and all snapshot blobs (`findings: []`, `ok: true`).

## 4. Before / After Benchmark Summary (`reports/context-optimization-benchmark.json`)

Reproducible command:
```powershell
python scripts/benchmark_context_opt.py --report reports/context-optimization-benchmark.json
```

| Scenario | Before (Measured Bytes) | After (Measured Bytes) | Reduction (Measured) | Est. Tokens Before -> After (`ceil(bytes/4)`) | Tool Calls | Local Latency (ms) | Embedded Faults Caught | Numeric Precision |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 1. 625 terrain raycasts (25x25 grid) | 199,554 B | 328 B | **99.84%** | 49,889 -> 82 | 1 -> 1 | 13.65 -> 209.07 | **4/4** | Exact (6 decimals) |
| 2. Rail coordinates (17,970 chars, 144 stations) | 17,970 B | 728 B | **95.95%** | 4,493 -> 182 | 1 -> 1 | 7.39 -> 143.93 | **3/3** | Exact |
| 3. Large Luau script (19,755 B, 541 lines) | 19,755 B | 1,445 B | **92.69%** | 4,939 -> 362 | 1 -> 2 | 10.03 -> 149.44 | **3/3** | Exact |
| 4. Repetitive console logs (50,985 B, 600 lines) | 50,985 B | 376 B | **99.26%** | 12,747 -> 94 | 1 -> 1 | 9.63 -> 148.39 | **3/3** (verbatim) | Exact |
| **Aggregate (4 heavy scenarios)** | **288,264 B** | **2,877 B** | **99.00%** | **72,066 -> 720** | — | — | **13/13 (100%)** | **100% preserved** |
| 5. Simple coding task (`helper.lua`, 199 B) | 199 B | 199 B | **0.00%** (bypass) | 50 -> 50 | 1 -> 1 | 1.31 -> 0.01 | 0/0 | Exact (`overhead_avoided: true`) |

*Measurement note:* Byte counts, tool call counts, local wall-clock latency, and fault recall are directly measured from live `context-mode@2.2.21` stdio MCP and upstream `filesystem_context.py`. Token counts (`ceil(bytes / 4)`) are estimates only. Actual provider subscription quota consumption depends on provider tokenizer, prompt caching, system prompt size, and billing tier and cannot be measured offline.

## 5. Live Machine Transaction & Rollback Reference

- Live additive installation command: `python scripts/portable.py upgrade-context-opt --apply`
- Transaction ID: `20261218T162637-32f386a4a253`
- Idempotence re-check: `python scripts/portable.py upgrade-context-opt` -> `changes: 0`, `conflicts: []`
- Rollback dry-run verified: `python scripts/portable.py rollback 20261218T162637-32f386a4a253` -> `ok: true`, `changes: 32`, `conflicts: []`
