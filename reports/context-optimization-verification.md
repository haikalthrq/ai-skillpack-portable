# Context Mode, Filesystem Context, Upstream Sync & Token Budget Verification Report

Date: 2026-12-19
Branch: `feat/context-mode-filesystem-context` (fast-forwarded to `main`)
Snapshot ID: `4652d2333421bd521a6f17a50450bc4cf2da1c0c5959a705eeeeae69dc848e0c`
Host Environment: Windows 11, Python `3.14.6`, Node.js `v24.22.3` (`>= 24.15.0` satisfied via system Node; isolated portable Node `24.15.0` downloader built in for older hosts), Git `2.55.0`.

## 1. Pinned Upstream Sources & Inventory Categories

| Component | Repository | Pinned Version / Commit | Verification / Integrity | License |
|---|---|---|---|---|
| `context-mode` | `https://github.com/mksglu/context-mode` | `2.2.21` (tag `v2.2.21`, commit `3569aa297b9d09cebb5c5597d2105301771a5017`, bundle build SHA `b149b2aded091deddcdff8f1a926ebaa58d45beb`) | npm integrity `sha512-yRYf8ME0gXKamwHxOdRZiFvcA1x7dbvqEvx+c3WalYoE7yYTRbPC6Bmw1IhDS15Gh5Ikd0Oy0Y4uB/BGT8l8JQ==`; upstream `SHA256SUMS` verified in bootstrap & verify | Elastic License 2.0 (`licenses/context-mode-ELv2.txt`) |
| `filesystem-context` | `https://github.com/muratcankoylan/Agent-Skills-for-Context-Engineering` (`skills/filesystem-context` subtree only) | commit `9f062cad10b9d2d46c0aa4206b025be6bb5a85b1` | Verbatim upstream files (`SKILL.md`, `references/implementation-patterns.md`, `scripts/filesystem_context.py`) + upstream MIT license; no other skills from upstream installed | MIT (`licenses/filesystem-context-MIT.txt`) |
| `opencode-ai` (pinned runtime) | npm `opencode-ai` | `1.19.6` (preserved repo pin; live host global CLI is `2.4.2`) | Verified in disposable-HOME integration test (`1.19.6`) and live host (`2.4.2`) | MIT |
| Safe upstream patch updates | `superpowers`, `emilkowalski/skills`, `mattpocock/skills`, `ui-ux-pro-max-skill`, `context7`, `playwright-mcp`, `agent-browser`, `agent-desktop` | `superpowers@522986dabe` (`v7.1.0`), `emil@82d613b20a`, `mattpocock@349eb10755`, `ui-ux-pro-max@babcba7506`, `@upstash/context7-mcp@4.9.15`, `@playwright/mcp@0.0.88`, `agent-browser@0.45.1`, `agent-desktop@1.4.1` | Verified via `validate_data.py`, `search.py`, disposable-HOME `integration_test.py --native --bootstrap` (18/18), and `codex_verify.py` (Context7: 2 tools, Playwright: 25 tools). Intentionally kept pinned: `impeccable@3.9.1` (pure-md, no v4 Rust downloader), `taste-skill` curated pure-md (no 35 MB photo kit), `ponytail@5.3.3` (avoids unused v5.4.0 band bloat & extra 7th skill). | Original upstream licenses preserved |

Inventory breakdown in `snapshot/manifest.json` and `reports/inventory.json`:
- **Core skills baseline (preserved):** `44`
- **Optimization skills (new separate category):** `1` (`filesystem-context`)
- **Plugin-bundled skills (separate categories):** `9` (`6` Ponytail + `3` Context Mode: `ctx-doctor`, `ctx-stats`, `ctx-upgrade`)
- **Portable skills total (Antigravity physical & Codex):** `54` (`44 + 1 + 6 + 3`), zero symlinks/junctions in Antigravity
- **OpenCode discovery total:** `55` (`54` portable + `1` OpenCode built-in `customize-opencode`)
- **Claude Code port total:** `51` (`44` core + `1` `filesystem-context` + `6` Ponytail; `ctx-{doctor,stats,upgrade}` excluded from `~/.claude/skills` because the native `context-mode@context-mode` Claude Code plugin provides them without duplication)

## 2. Always-Loaded Token Budget Optimization (100% Lossless)

Measured directly across snapshot blobs before vs after optimization (preserving 100% of trigger phrases, precedence rules, upstream bodies, and verbatim `filesystem-context` / `ctx-*` frontmatter):

| Always-Loaded Prompt Surface | Before (Measured) | After (Measured) | Saved (Measured) | Reduction | Est. Tokens Saved (`ceil(B/4)`) |
|---|---:|---:|---:|---:|---:|
| 54-skill catalog (`name` + `description` raw) | 12,200 B | 7,935 B | -4,265 B | **-35.0%** | ~1,067 tok / session |
| `.config/opencode/AGENTS.md` | 8,994 B | 5,071 B | -3,923 B | **-43.6%** | ~981 tok / session |
| `.claude/CLAUDE.md` (removed 3x duplicate command rules) | 6,840 B | 4,371 B | -2,469 B | **-36.1%** | ~618 tok / session |
| `.codex/AGENTS.md` | 2,677 B | 2,504 B | -173 B | **-6.5%** | ~44 tok / session |
| `.gemini/GEMINI.md` | 2,557 B | 2,384 B | -173 B | **-6.8%** | ~44 tok / session |
| `.agents/AGENTS.md` | 2,273 B | 2,100 B | -173 B | **-7.6%** | ~44 tok / session |

Additionally, 3 strictly manual/optional helper skills (`design-taste-frontend-v1`, `find-docs`, `context7-mcp`) now carry `disable-model-invocation: true` so Claude Code omits them from always-loaded auto-discovery while keeping slash invocation 100% intact.

## 3. Verification Matrix (Installed vs Detected vs Functionally Tested vs Unverified)

| Platform | Native vs Fallback | Installed (Live Host) | Detected | Functionally Tested | Automatic Activation (Zero Tool/Skill Name in Prompt) | Unverified / Remaining Limit |
|---|---|---|---|---|---|---|
| **Claude Code** (`2.1.322`) | Native plugin (`context-mode@context-mode`) + native hooks + deduplicated `CLAUDE.md` + `~/.claude/skills/filesystem-context` | Yes | Yes (`context-mode doctor --agents claude-code` = `PASS`: parse, list, copy, mcp, hook, hook-registered, hook-enabled, hook-runs, skills) | Yes: disposable-HOME plugin registration + live `claude -p` init connected `plugin:context-mode:context-mode:connected`, fired `SessionStart` (`outcome: success`) & `UserPromptSubmit` -> wrote 2 `prompt` rows in `~/.context-mode/projects/acce41c899430882/context.db` | Hooks & plugin startup proven automatically on fresh session | Full live Claude LLM tool-call turn blocked solely by expired local Claude OAuth token (`OAuth session expired`) — requires `claude auth login` |
| **OpenAI Codex** (`0.170.0`) | Native local marketplace plugin (`context-mode@context-mode`, includes MCP without duplicate `[mcp_servers.context-mode]`) + `AGENTS.md` rule + `~/.agents/skills/filesystem-context` | Yes (`[hooks.state]` untouched, 4/4 plugin hooks kept `untrusted`) | Yes (`codex plugin list`, `codex mcp get context-mode`, 54/54 portable skills in disposable-HOME `codex_verify.py`) | Yes: disposable-HOME Codex app-server verified 4 MCPs (`ecc-memory-vault`: 4, `context7@4.9.15`: 2, `playwright@0.0.88`: 25, `context-mode@2.2.21`: 9) with `hook_trust_granted: false` | **Proven end-to-end:** fresh `codex exec` auto-called `mcp:context-mode:ctx_execute` (3 SQLite events in `0035241d619861ac/context.db`, 4/4 terrain faults exact); fresh planning prompt auto-activated `filesystem-context`; simple `helper.lua` bypassed Context Mode (`context_mode_activated: false`) | Codex plugin hooks remain `untrusted` by design (never auto-approved); review & approve via `/hooks` if desired |
| **OpenCode** (pinned `1.19.6` & live `2.4.2`) | Official in-process plugin (`opencode/plugin.js`, supports both 1.x `server()` and 2.x `setup()`) + `mcp.context-mode` (via portable `node24-run.mjs`) + `ctx-*` skills + slimmed `AGENTS.md` + `filesystem-context` | Yes (additive merge preserving all live providers, keys, models, and MCPs) | Yes: `1.19.6` discovered 55/55 exact skills in disposable-HOME; live `2.4.2` logged `mcp connected server=context-mode tools=9` & `loading plugin ... context-mode/opencode/plugin.js` | Yes: disposable-HOME `1.19.6` native discovery + `context-mode@2.2.21` stdio MCP + live `2.4.2` end-to-end execution | **Proven end-to-end on live 2.4.2:** plugin hooks wrote 9 SQLite events (`prompt`, `cmd`/`Bash`, `cost`) in `9755ba1aa2ab4111/context.db`; planning prompt auto-invoked `skill({"id": "filesystem-context"})`; simple `helper.lua` used 1 direct `read` | `context-mode doctor --agents opencode` flags string-equality warning on custom `node24-run.mjs` wrapper + POSIX slashes (intentional portable adaptation; verified working at runtime) |
| **Google Antigravity Desktop/App & IDE** | Fallback architecture (`context-mode@2.2.21` lists `antigravity` in `UNSUPPORTED_HOSTS`): workspace-aware stdio MCP (`antigravity-mcp.mjs`, 9 tools) + selective native `~/.gemini/config/hooks.json` (`context-mode-hook.mjs`) + 54 physical skill directories + concise `GEMINI.md` | Yes (physical directories only: 56 total live skills, `0` symlinks/junctions; preserves `Roblox_Studio`, `ecc-memory-vault`, `context7`, `playwright`, `libreterrain`, `rea`, `aisubs-image-fallback`) | Yes: live Antigravity runtime surfaced `context-mode` (9 lazy MCP tools), `filesystem-context` skill, and `# Context optimization` user rule | Yes: live Antigravity `call_mcp_tool(context-mode, ctx_execute)` returned `antigravity-live-ctx-execute-ok 625`; `context-mode-hook.mjs` verified selectively blocking >48 KB unranged reads & >16 KB raw dumps while allowing small/ranged/simple commands | Live Antigravity host loaded MCP, physical skill, and global routing rule; `ctx_execute` succeeded without `NO_PROJECT` | Antigravity `PostToolUse` does not receive tool stdout/result body (host API limit), so post-hoc MCP replacement relies on routing + proactive `ctx_*` / `PreToolUse` guard |

## 4. Repository Test Suites & Security Scans

1. **Unit & Regression Tests (`python -m unittest discover -s tests -v`):**
   - `71` tests ran, `OK (skipped=1)` (1 POSIX permission mode check skipped on Windows).
2. **Disposable-HOME Windows Full Integration Test (`reports/windows-integration.json`):**
   - Command: `python scripts/integration_test.py --native --bootstrap --report reports/windows-integration.json`
   - Result: `ok: true`, **18/18 checks passed** (`opencode 1.19.6`, `agent-browser 0.45.1`, `uipro 2.15.0`, `agent-desktop 1.4.1`, `context-mode 2.2.21`, `context7@4.9.15`, `playwright@0.0.88`, `54/54` Antigravity physical skills, `55/55` OpenCode native discovery, `54/54` Codex portable skills with `hook_trust_granted: false`, idempotent backup recapture, and full rollback idempotence).
3. **Snapshot Verification (`python scripts/portable.py verify`):**
   - Result: `ok: true`, `1422` files, `39` aliases, `55` expected OpenCode skills, `936` unique blobs, `0` errors.
4. **Secret Scanning (`reports/secret-scan.json`):**
   - Pinned Gitleaks `8.30.1` + repository custom scanner across working tree and all snapshot blobs (`findings: []`, `ok: true`).

## 5. Before / After Workload Benchmark Summary (`reports/context-optimization-benchmark.json`)

| Scenario | Before (Measured Bytes) | After (Measured Bytes) | Reduction (Measured) | Est. Tokens Before -> After (`ceil(bytes/4)`) | Tool Calls | Local Latency (ms) | Embedded Faults Caught | Numeric Precision |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 1. 625 terrain raycasts (25x25 grid) | 199,554 B | 328 B | **99.84%** | 49,889 -> 82 | 1 -> 1 | 13.25 -> 394.78 | **4/4** | Exact (6 decimals) |
| 2. Rail coordinates (17,970 chars, 144 stations) | 17,970 B | 728 B | **95.95%** | 4,493 -> 182 | 1 -> 1 | 10.53 -> 211.03 | **3/3** | Exact |
| 3. Large Luau script (19,755 B, 541 lines) | 19,755 B | 1,445 B | **92.69%** | 4,939 -> 362 | 1 -> 2 | 13.98 -> 212.30 | **3/3** | Exact |
| 4. Repetitive console logs (50,985 B, 600 lines) | 50,985 B | 376 B | **99.26%** | 12,747 -> 94 | 1 -> 1 | 11.66 -> 195.00 | **3/3** (verbatim) | Exact |
| **Aggregate (4 heavy scenarios)** | **288,264 B** | **2,877 B** | **99.00%** | **72,066 -> 720** | — | — | **13/13 (100%)** | **100% preserved** |
| 5. Simple coding task (`helper.lua`, 199 B) | 199 B | 199 B | **0.00%** (bypass) | 50 -> 50 | 1 -> 1 | 9.46 -> 0.01 | 0/0 | Exact (`overhead_avoided: true`) |

## 6. Live Machine Transactions & Rollback Reference

- Initial Context Mode + `filesystem-context` additive install: `20261218T162637-32f386a4a253`
- Token-budget optimization + upstream patch live sync: `20261218T180640-1c7596bf8dde` (`340` files updated; `rollback_preview_ok: true`, `rollback_conflicts: []`)
