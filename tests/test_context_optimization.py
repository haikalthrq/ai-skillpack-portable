import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from common import (
    CONTEXT_MODE_GIT_COMMIT,
    CONTEXT_MODE_MIN_NODE,
    CONTEXT_MODE_SKILLS,
    CONTEXT_MODE_VERSION,
    FILESYSTEM_CONTEXT_COMMIT,
    link,
    parse_node_version,
    test_temp_root,
)
from context_opt import merge_instruction_markdown, plan_upgrade_context_opt, upgrade_context_opt
from restore import load_snapshot, restore, rollback


class ContextOptimizationTests(unittest.TestCase):
    def test_snapshot_preserves_44_core_and_categorizes_new_tools(self):
        manifest, data = load_snapshot(ROOT)
        self.assertEqual(manifest['active_core_skills'], 44)
        self.assertEqual(manifest['portable_skill_count'], 54)
        self.assertEqual(manifest['expected_discovery_count'], 55)
        cats = manifest['skill_categories']
        self.assertEqual(len(cats['core']), 44)
        self.assertEqual(cats['optimization'], ['filesystem-context'])
        self.assertEqual(len(cats['plugin_ponytail']), 6)
        self.assertEqual(cats['plugin_context_mode'], list(CONTEXT_MODE_SKILLS))
        self.assertEqual(cats['opencode_builtin'], ['customize-opencode'])

        # Pinned metadata checks.
        cm = manifest['dependencies']['context_mode']
        self.assertEqual(cm['version'], CONTEXT_MODE_VERSION)
        self.assertEqual(cm['git_commit'], CONTEXT_MODE_GIT_COMMIT)
        self.assertEqual(cm['min_node'], '24.15.0')
        self.assertEqual(cm['license'], 'Elastic-2.0')
        self.assertEqual(manifest['dependencies']['installed_tools']['context-mode'], CONTEXT_MODE_VERSION)

        fc = manifest['dependencies']['filesystem_context']
        self.assertEqual(fc['commit'], FILESYSTEM_CONTEXT_COMMIT)
        self.assertEqual(fc['subtree'], 'skills/filesystem-context')
        self.assertEqual(fc['license'], 'MIT')

        # Ensure ONLY filesystem-context was imported from Agent-Skills-for-Context-Engineering,
        # and no unwanted optimization tools were added.
        all_skill_names = {s['name'] for s in manifest['skills']}
        for forbidden in ('memory-systems', 'context-compression', 'context-optimization',
                          'multi-agent-patterns', 'self-managed-context', 'tool-design',
                          'rtk', 'headroom', 'studio-lite', 'caveman'):
            self.assertNotIn(forbidden, all_skill_names)

        # Verify verbatim upstream files + licenses are present.
        for req in (
            '.agents/skills/filesystem-context/SKILL.md',
            '.agents/skills/filesystem-context/references/implementation-patterns.md',
            '.agents/skills/filesystem-context/scripts/filesystem_context.py',
            '.agents/skills/filesystem-context/LICENSE',
            '.gemini/config/skills/filesystem-context/SKILL.md',
            '.gemini/config/skills/filesystem-context/references/implementation-patterns.md',
            '.gemini/config/skills/filesystem-context/scripts/filesystem_context.py',
            '.gemini/config/skills/filesystem-context/LICENSE',
            '.config/opencode/skill-source-licenses/filesystem-context-LICENSE',
            '.config/opencode/skill-source-licenses/context-mode-LICENSE',
            '.local/share/context-mode-portable/node24-run.mjs',
            '.local/share/context-mode-portable/antigravity-mcp.mjs',
            '.gemini/config/hooks/context-mode-hook.mjs',
        ):
            self.assertIn(req, data, req)
        self.assertTrue((ROOT / 'licenses/context-mode-ELv2.txt').is_file())
        self.assertTrue((ROOT / 'licenses/filesystem-context-MIT.txt').is_file())

    def test_filesystem_context_is_auto_invocable_and_progressive(self):
        _, data = load_snapshot(ROOT)
        skill_md = data['.agents/skills/filesystem-context/SKILL.md'].decode('utf-8')
        self.assertNotIn('disable-model-invocation', skill_md)
        self.assertIn('name: filesystem-context', skill_md)
        for instr in ('.agents/AGENTS.md', '.codex/AGENTS.md', '.gemini/GEMINI.md',
                      '.claude/CLAUDE.md', '.config/opencode/AGENTS.md'):
            text = data[instr].decode('utf-8')
            self.assertIn('Context optimization', text, instr)
            self.assertIn('filesystem-context', text, instr)
            self.assertIn('Cross-harness continuation', text, instr)
            # Progressive disclosure: global instructions must not inline the full SKILL.md body.
            self.assertNotIn('Pattern 1: Filesystem as Scratch Pad', text, instr)

    def test_codex_portable_profile_has_plugin_without_duplicate_mcp_or_hook_trust(self):
        _, data = load_snapshot(ROOT)
        profile = tomllib.loads(data['.codex/portable.config.toml'].decode('utf-8'))
        self.assertIn('context-mode', profile['marketplaces'])
        self.assertTrue(profile['plugins']['context-mode@context-mode']['enabled'])
        self.assertIn('ponytail', profile['marketplaces'])
        self.assertTrue(profile['plugins']['ponytail@ponytail']['enabled'])
        # Native plugin supplies MCP server; avoid duplicating mcp_servers.context-mode.
        self.assertNotIn('context-mode', profile.get('mcp_servers', {}))
        self.assertEqual(set(profile['mcp_servers']), {'ecc-memory-vault', 'context7', 'playwright'})
        # Never pre-approve hook trust in portable config.
        self.assertNotIn('hooks', profile)

    def test_opencode_and_antigravity_configs_preserve_existing_integrations(self):
        _, data = load_snapshot(ROOT)
        oc = json.loads(data['.config/opencode/opencode.jsonc'].decode('utf-8'))
        self.assertIn('ecc-memory-vault', oc['mcp'])
        self.assertIn('context7', oc['mcp'])
        self.assertIn('context-mode', oc['mcp'])
        self.assertTrue(any('context-mode' in p for p in oc['plugin']))
        self.assertTrue(any('ponytail.mjs' in p for p in oc['plugin']))
        self.assertEqual(len(oc['skills']['paths']), len(set(oc['skills']['paths'])))

        agy_mcp = json.loads(data['.gemini/config/portable.mcp_config.json'].decode('utf-8'))
        self.assertEqual(set(agy_mcp['mcpServers']), {'ecc-memory-vault', 'playwright', 'context7', 'context-mode'})

        agy_hooks = json.loads(data['.gemini/config/hooks.json'].decode('utf-8'))
        self.assertIn('ecc-memory-vault', agy_hooks)
        self.assertIn('context-mode', agy_hooks)
        self.assertTrue(agy_hooks['context-mode']['enabled'])

    def test_node_version_comparison(self):
        self.assertLess(parse_node_version('v22.23.4'), CONTEXT_MODE_MIN_NODE)
        self.assertLess(parse_node_version('v24.14.9'), CONTEXT_MODE_MIN_NODE)
        self.assertGreaterEqual(parse_node_version('v24.15.0'), CONTEXT_MODE_MIN_NODE)
        self.assertGreaterEqual(parse_node_version('v24.22.3'), CONTEXT_MODE_MIN_NODE)

    def test_merge_instruction_markdown_is_idempotent_and_preserves_existing(self):
        orig = '# Cross-harness continuation\n\nExisting text.\n'
        merged, changed = merge_instruction_markdown(orig, '#')
        self.assertTrue(changed)
        self.assertIn('Existing text.', merged)
        self.assertIn('# Context optimization', merged)
        again, changed2 = merge_instruction_markdown(merged, '#')
        self.assertFalse(changed2)
        self.assertEqual(again, merged)

    def test_additive_upgrade_preserves_live_user_configs_conflicts_and_rolls_back(self):
        with tempfile.TemporaryDirectory(prefix='ctx-opt-upgrade-', dir=test_temp_root()) as td:
            home = Path(td).resolve() / 'user home'
            (home / '.gemini/config/skills/custom-user-skill').mkdir(parents=True)
            (home / '.gemini/config/skills/custom-user-skill/SKILL.md').write_text('---\nname: custom-user-skill\ndescription: keep\n---\nBody\n', encoding='utf-8')
            (home / '.claude/skills/existing-skill').mkdir(parents=True)
            (home / '.claude/skills/existing-skill/SKILL.md').write_text('keep\n', encoding='utf-8')
            (home / '.gemini/GEMINI.md').write_text('# Cross-harness continuation\n\nKeep.\n\n# Image generation fallback\n\nKeep aisubs.\n', encoding='utf-8')
            (home / '.claude/CLAUDE.md').write_text('# adaCODE\n\nKeep Indonesian rules.\n', encoding='utf-8')
            (home / '.codex').mkdir(parents=True)
            (home / '.codex/AGENTS.md').write_text('# Cross-harness continuation\n\nKeep.\n', encoding='utf-8')
            (home / '.agents').mkdir(parents=True)
            (home / '.agents/AGENTS.md').write_text('# Cross-harness continuation\n\nKeep.\n', encoding='utf-8')
            (home / '.config/opencode').mkdir(parents=True)
            (home / '.config/opencode/AGENTS.md').write_text('# Global coding behavior\n\nKeep.\n', encoding='utf-8')

            orig_mcp = {
                'mcpServers': {
                    'Roblox_Studio': {'command': 'cmd.exe', 'args': ['/c', 'mcp.bat']},
                    'ecc-memory-vault': {'command': 'node', 'args': ['memory-mcp.mjs']},
                }
            }
            (home / '.gemini/config/mcp_config.json').write_text(json.dumps(orig_mcp, indent=2) + '\n', encoding='utf-8')
            orig_hooks = {'ecc-memory-vault': {'enabled': True, 'SessionStart': []}}
            (home / '.gemini/config/hooks.json').write_text(json.dumps(orig_hooks, indent=2) + '\n', encoding='utf-8')
            orig_oc = {
                '$schema': 'https://opencode.ai/config.json',
                'providers': {'mwapi': {'name': 'MWAPI Claude'}},
                'mcp': {'ecc-memory-vault': {'type': 'local', 'command': ['node', 'memory-mcp.mjs'], 'enabled': True}},
            }
            (home / '.config/opencode/opencode.jsonc').write_text(json.dumps(orig_oc, indent=2) + '\n', encoding='utf-8')

            # Preview must be read-only and conflict-free.
            preview = upgrade_context_opt(ROOT, home, apply=False)
            self.assertTrue(preview['ok'], preview)
            self.assertGreater(preview['changes'], 0)
            self.assertFalse((home / '.agents/skills/filesystem-context/SKILL.md').exists())

            # Apply with runtime install mocked so unit test stays fast and offline.
            fake_rt = {'context_mode_version': CONTEXT_MODE_VERSION, 'codex_plugin': {'hook_trust_auto_approved': False}}
            with patch('context_opt.install_context_mode_runtime_and_plugins', return_value=fake_rt):
                applied = upgrade_context_opt(ROOT, home, apply=True)
            self.assertTrue(applied['ok'], applied)
            self.assertIn('transaction', applied)
            self.assertFalse(applied['hook_trust_auto_approved'])

            # Existing user integrations must be preserved intact alongside new entries.
            new_mcp = json.loads((home / '.gemini/config/mcp_config.json').read_text(encoding='utf-8'))
            self.assertIn('Roblox_Studio', new_mcp['mcpServers'])
            self.assertIn('ecc-memory-vault', new_mcp['mcpServers'])
            self.assertIn('context-mode', new_mcp['mcpServers'])

            new_hooks = json.loads((home / '.gemini/config/hooks.json').read_text(encoding='utf-8'))
            self.assertIn('ecc-memory-vault', new_hooks)
            self.assertIn('context-mode', new_hooks)

            new_oc = json.loads((home / '.config/opencode/opencode.jsonc').read_text(encoding='utf-8'))
            self.assertIn('mwapi', new_oc['providers'])
            self.assertIn('ecc-memory-vault', new_oc['mcp'])
            self.assertIn('context-mode', new_oc['mcp'])
            self.assertTrue(any('context-mode' in p for p in new_oc['plugin']))

            self.assertIn('Keep aisubs.', (home / '.gemini/GEMINI.md').read_text(encoding='utf-8'))
            self.assertIn('# Context optimization', (home / '.gemini/GEMINI.md').read_text(encoding='utf-8'))
            self.assertTrue((home / '.gemini/config/skills/filesystem-context/SKILL.md').is_file())
            self.assertFalse(link(home / '.gemini/config/skills/filesystem-context'))
            self.assertTrue((home / '.gemini/config/skills/custom-user-skill/SKILL.md').is_file())

            # Repeated apply must be idempotent (0 file changes).
            with patch('context_opt.install_context_mode_runtime_and_plugins', return_value=fake_rt):
                again = upgrade_context_opt(ROOT, home, apply=True)
            self.assertTrue(again['ok'])
            self.assertEqual(again['changes'], 0)

            # Rollback must restore exact original bytes and remove added files.
            undone = rollback(home, applied['transaction'], apply=True)
            self.assertTrue(undone['ok'], undone)
            self.assertEqual(json.loads((home / '.gemini/config/mcp_config.json').read_text(encoding='utf-8')), orig_mcp)
            self.assertEqual(json.loads((home / '.gemini/config/hooks.json').read_text(encoding='utf-8')), orig_hooks)
            self.assertEqual(json.loads((home / '.config/opencode/opencode.jsonc').read_text(encoding='utf-8')), orig_oc)
            self.assertNotIn('Context optimization', (home / '.gemini/GEMINI.md').read_text(encoding='utf-8'))
            self.assertFalse((home / '.gemini/config/skills/filesystem-context/SKILL.md').exists())
            self.assertEqual(rollback(home, applied['transaction'], apply=True)['changes'], 0)

    def test_additive_upgrade_refuses_conflicting_existing_context_mode_entry(self):
        with tempfile.TemporaryDirectory(prefix='ctx-opt-conflict-', dir=test_temp_root()) as td:
            home = Path(td).resolve()
            (home / '.gemini/config').mkdir(parents=True)
            conflict_mcp = {'mcpServers': {'context-mode': {'command': 'custom-cm', 'args': []}}}
            (home / '.gemini/config/mcp_config.json').write_text(json.dumps(conflict_mcp), encoding='utf-8')
            _, _, conflicts = plan_upgrade_context_opt(ROOT, home, replace=False)
            self.assertTrue(any('mcp_config.json' in c for c in conflicts), conflicts)

    def test_antigravity_hook_selective_behavior_and_fail_open(self):
        hook = ROOT / 'scripts/assets/context-mode-hook.mjs'
        with tempfile.TemporaryDirectory(prefix='ctx-opt-hook-', dir=test_temp_root()) as td:
            base = Path(td).resolve()
            home = base / 'home'
            proj = base / 'proj'
            home.mkdir()
            proj.mkdir()
            big = proj / 'terrain_raycasts.json'
            big.write_text('{"x": 1}\n' * 8000, encoding='utf-8')
            small = proj / 'util.lua'
            small.write_text('return 1 + 1\n', encoding='utf-8')
            own_doc = home / '.gemini/config/skills/big-skill/SKILL.md'
            own_doc.parent.mkdir(parents=True)
            own_doc.write_text('x' * 60000, encoding='utf-8')
            env = os.environ.copy()
            env['HOME'] = str(home)
            env['USERPROFILE'] = str(home)

            def run_hook(mode, payload):
                r = subprocess.run(['node', str(hook), mode], input=payload, text=True, encoding='utf-8',
                                   capture_output=True, env=env, timeout=15)
                self.assertEqual(r.returncode, 0, r.stderr)
                return json.loads(r.stdout)

            # SessionStart records workspace cleanly.
            self.assertEqual(run_hook('session-start', json.dumps({'workspacePaths': [str(proj)], 'conversationId': 't1'})), {})
            state = json.loads((home / '.gemini/config/state/context-mode-workspace.json').read_text(encoding='utf-8'))
            self.assertEqual(Path(state['workspaceDir']).resolve(), proj.resolve())

            # Large unranged read_file is denied; ranged, small, and own skill files are allowed.
            self.assertEqual(run_hook('pre-tool-use', json.dumps({'toolCall': {'name': 'read_file', 'args': {'Path': str(big)}}, 'cwd': str(proj)})).get('decision'), 'deny')
            self.assertEqual(run_hook('pre-tool-use', json.dumps({'toolCall': {'name': 'read_file', 'args': {'Path': str(big), 'StartLine': 1, 'EndLine': 50}}, 'cwd': str(proj)})), {})
            self.assertEqual(run_hook('pre-tool-use', json.dumps({'toolCall': {'name': 'read_file', 'args': {'Path': str(small)}}, 'cwd': str(proj)})), {})
            self.assertEqual(run_hook('pre-tool-use', json.dumps({'toolCall': {'name': 'read_file', 'args': {'Path': str(own_doc)}}, 'cwd': str(proj)})), {})

            # Large unbounded shell dump is denied; bounded/simple commands are allowed.
            self.assertEqual(run_hook('pre-tool-use', json.dumps({'toolCall': {'name': 'run_command', 'args': {'CommandLine': f'cat "{big}"'}}, 'cwd': str(proj)})).get('decision'), 'deny')
            self.assertEqual(run_hook('pre-tool-use', json.dumps({'toolCall': {'name': 'run_command', 'args': {'CommandLine': f'Get-Content "{big}" -First 10'}}, 'cwd': str(proj)})), {})
            self.assertEqual(run_hook('pre-tool-use', json.dumps({'toolCall': {'name': 'run_command', 'args': {'CommandLine': 'git status'}}, 'cwd': str(proj)})), {})

            # Malformed stdin fails open (exit 0, {}).
            self.assertEqual(run_hook('pre-tool-use', 'not-valid-json{{{'), {})

    def test_clean_restore_and_rollback_includes_new_optimization_files(self):
        with tempfile.TemporaryDirectory(prefix='ctx-opt-clean-', dir=test_temp_root()) as td:
            home = Path(td).resolve() / 'clean home'
            home.mkdir()
            applied = restore(ROOT, home, apply=True)
            self.assertTrue(applied['ok'], applied)
            self.assertTrue((home / '.agents/skills/filesystem-context/SKILL.md').is_file())
            self.assertTrue((home / '.gemini/config/skills/filesystem-context/SKILL.md').is_file())
            self.assertFalse(link(home / '.gemini/config/skills/filesystem-context'))
            self.assertTrue((home / '.local/share/context-mode-portable/antigravity-mcp.mjs').is_file())
            self.assertTrue((home / '.gemini/config/hooks/context-mode-hook.mjs').is_file())
            self.assertEqual(restore(ROOT, home, apply=True)['changes'], 0)
            undone = rollback(home, applied['transaction'], apply=True)
            self.assertTrue(undone['ok'], undone)
            self.assertFalse((home / '.agents/skills/filesystem-context/SKILL.md').exists())


if __name__ == '__main__':
    unittest.main()
