# Agent instructions

For installation or migration, follow [INSTALL.md](INSTALL.md) and execute the steps. The install request authorizes ordinary setup; ask only for a required user action or a decision about conflicting files.

For maintenance, read [MIGRATION-BRIEF.md](MIGRATION-BRIEF.md). Preserve installed source bytes, pinned dependencies, secret exclusion, preview, conflict checks and rollback. Keep `backup` out of installation: it replaces the published snapshot with the current machine's state.

Support Claude Code, Codex, OpenCode and Google Antigravity App/IDE. Antigravity global skills belong at `.gemini/config/skills/<skill>/SKILL.md` under the target home. Restore them as physical directory copies with their supporting files on every OS. Windows Antigravity does not follow junctions/reparse points. Reject linked destinations, including with `--replace`, and preserve their targets. Check frontmatter, file hashes and physical directories; report native scanner/routing tests separately.

The active core baseline remains 44 unique skills. Exclude retired `caveman`, `officecli` and `graphify` content (and do not install RTK, Headroom, or Studio Lite). Report the optimization skill (`filesystem-context`), plugin-bundled skills (six Ponytail skills and three Context Mode skills: `ctx-doctor`, `ctx-stats`, `ctx-upgrade`), and OpenCode's built-in (`customize-opencode`) as separate categories from the 44-skill core baseline.

Context Mode is pinned to `2.2.21` (requires Node.js >= `24.15.0` or the isolated portable Node `24.15.0` fallback runtime) and `filesystem-context` is pinned to commit `9f062cad10b9d2d46c0aa4206b025be6bb5a85b1`. Never auto-approve Codex hook trust (`[hooks.state]`) or overwrite conflicting user configs without explicit approval. Use `portable.py upgrade-context-opt` (preview first) for non-destructive additive upgrades on existing customized homes.

`~/.claude/skills` belongs to Claude Code. Its physical folders are normally `scripts/claude_port.py` copies, not old or duplicate OpenCode skills, even though their size and frontmatter differ from `~/.agents/skills`. Never delete, replace or relink them while working on OpenCode, Codex or Antigravity. If OpenCode loads skills from that folder, fix its `skills.paths` and set `OPENCODE_DISABLE_CLAUDE_CODE_SKILLS=1`.

Custom OpenCode providers, MCP servers and local skills are user data that the snapshot does not contain. A request to match this repository does not cover removing them: list what `--replace` would drop and ask first.

Keep credentials, browser sessions, trust decisions, private projects and vault contents out of the repository and logs. Existing config and MCP-list JSON can contain secrets. Use disposable homes for integration tests and label historical test results.
