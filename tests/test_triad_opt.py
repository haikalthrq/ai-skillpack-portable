import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from common import TRIAD_COMMIT, TRIAD_REPO, TRIAD_SKILL_SHA256, link, sha, test_temp_root
from restore import rollback
from triad_opt import (
    INSTRUCTION_TARGETS,
    LICENSE_DESTINATION,
    PROFILE_DESTINATION,
    SKILL_DESTINATIONS,
    load_pinned_triad_assets,
    merge_triad_instruction_markdown,
    upgrade_triad,
)


class TriadAdditiveUpgradeTests(unittest.TestCase):
    def test_pinned_assets_match_hash_and_are_valid(self):
        assets = load_pinned_triad_assets(ROOT)
        self.assertEqual(sha(assets['skill']), TRIAD_SKILL_SHA256)
        skill_text = assets['skill'].decode('utf-8')
        self.assertIn('name: triad-orchestrator', skill_text)
        self.assertIn('description:', skill_text)
        profile = json.loads(assets['profile'].decode('utf-8'))
        self.assertEqual(profile['name'], 'global-default-triad')
        self.assertTrue(profile['builder']['strict_mcp'])
        self.assertIn('MIT License', assets['license'].decode('utf-8'))

    def test_merge_instruction_markdown_is_idempotent_and_preserves_eol(self):
        orig_lf = '# Cross-harness continuation\n\nExisting.\n'
        merged, changed = merge_triad_instruction_markdown(orig_lf, '#')
        self.assertTrue(changed)
        self.assertIn('# TRIAD orchestration', merged)
        self.assertIn('Existing.', merged)
        again, changed2 = merge_triad_instruction_markdown(merged, '#')
        self.assertFalse(changed2)
        self.assertEqual(again, merged)

        orig_crlf = '# Existing\r\n\r\nKeep.\r\n'
        merged_crlf, changed_crlf = merge_triad_instruction_markdown(orig_crlf, '##')
        self.assertTrue(changed_crlf)
        self.assertIn('## TRIAD orchestration\r\n\r\n', merged_crlf)
        self.assertNotIn('\n', merged_crlf.replace('\r\n', ''))

    def test_preview_apply_idempotency_conflict_and_full_rollback(self):
        with tempfile.TemporaryDirectory(prefix='triad-upgrade-', dir=test_temp_root()) as td:
            home = Path(td).resolve() / 'user home'
            (home / '.gemini/config/skills/custom-skill').mkdir(parents=True)
            (home / '.gemini/config/skills/custom-skill/SKILL.md').write_text('keep\n', encoding='utf-8')
            (home / '.gemini/GEMINI.md').write_text('# Cross-harness continuation\n\nKeep.\n', encoding='utf-8')
            (home / '.claude').mkdir(parents=True)
            (home / '.claude/CLAUDE.md').write_text('# Platform\n\nKeep Claude.\n', encoding='utf-8')
            (home / '.codex').mkdir(parents=True)
            (home / '.codex/AGENTS.md').write_text('# Cross-harness continuation\n\nKeep Codex.\n', encoding='utf-8')
            (home / '.agents').mkdir(parents=True)
            (home / '.agents/AGENTS.md').write_text('# Cross-harness continuation\n\nKeep Agents.\n', encoding='utf-8')
            (home / '.config/opencode').mkdir(parents=True)
            (home / '.config/opencode/AGENTS.md').write_text('# OpenCode\n\nKeep OC.\n', encoding='utf-8')

            orig_gemini = (home / '.gemini/GEMINI.md').read_bytes()
            orig_claude = (home / '.claude/CLAUDE.md').read_bytes()

            # 1. Read-only preview writes nothing
            preview = upgrade_triad(ROOT, home, apply=False, is_windows=True)
            self.assertTrue(preview['ok'])
            self.assertEqual(preview['triad_repo'], TRIAD_REPO)
            self.assertEqual(preview['triad_commit'], TRIAD_COMMIT)
            self.assertGreaterEqual(preview['changes'], 12)
            self.assertFalse((home / PROFILE_DESTINATION).exists())
            self.assertFalse((home / SKILL_DESTINATIONS[0]).exists())
            self.assertEqual((home / '.gemini/GEMINI.md').read_bytes(), orig_gemini)

            # 2. Apply installs physical skill copies, license, profile, POSIX+Windows shims, and rules
            applied = upgrade_triad(ROOT, home, apply=True, is_windows=True)
            self.assertTrue(applied['ok'])
            self.assertIn('transaction', applied)
            tx = applied['transaction']

            for rel in SKILL_DESTINATIONS:
                dst = home / rel
                self.assertTrue(dst.is_file(), rel)
                self.assertFalse(link(dst))
                self.assertFalse(link(dst.parent))
                self.assertEqual(sha(dst.read_bytes()), TRIAD_SKILL_SHA256)

            self.assertTrue((home / LICENSE_DESTINATION).is_file())
            self.assertTrue((home / PROFILE_DESTINATION).is_file())
            self.assertTrue((home / '.local/bin/triad').is_file())
            self.assertTrue((home / '.local/bin/triad.cmd').is_file())
            self.assertIn('TRIAD_HOME', (home / '.local/bin/triad.cmd').read_text(encoding='utf-8'))

            # Existing custom skills and rules are preserved
            self.assertEqual((home / '.gemini/config/skills/custom-skill/SKILL.md').read_text(encoding='utf-8'), 'keep\n')
            for rel, heading in INSTRUCTION_TARGETS:
                text = (home / rel).read_text(encoding='utf-8')
                self.assertIn(f'{heading} TRIAD orchestration', text, rel)
                self.assertIn('Keep', text, rel)

            # 3. Repeated apply is a no-op (0 changes), even if a file has group-writable 0o664 mode
            if os.name != 'nt':
                (home / SKILL_DESTINATIONS[0]).chmod(0o664)
            again = upgrade_triad(ROOT, home, apply=True, is_windows=True)
            self.assertTrue(again['ok'])
            self.assertEqual(again['changes'], 0)
            self.assertNotIn('transaction', again)
            if os.name != 'nt':
                (home / SKILL_DESTINATIONS[0]).chmod(0o644)

            # 4. Rollback restores original files byte-for-byte and removes newly created files
            rb = rollback(home, tx, apply=True)
            self.assertTrue(rb['ok'])
            self.assertEqual((home / '.gemini/GEMINI.md').read_bytes(), orig_gemini)
            self.assertEqual((home / '.claude/CLAUDE.md').read_bytes(), orig_claude)
            self.assertFalse((home / PROFILE_DESTINATION).exists())
            self.assertFalse((home / '.local/bin/triad').exists())
            self.assertFalse((home / '.local/bin/triad.cmd').exists())
            for rel in SKILL_DESTINATIONS:
                self.assertFalse((home / rel).exists(), rel)
            self.assertEqual((home / '.gemini/config/skills/custom-skill/SKILL.md').read_text(encoding='utf-8'), 'keep\n')

            # Repeated rollback is a no-op
            rb2 = rollback(home, tx, apply=True)
            self.assertTrue(rb2['ok'])
            self.assertEqual(rb2['changes'], 0)

    def test_existing_custom_profile_conflicts_without_replace_and_succeeds_with_replace(self):
        with tempfile.TemporaryDirectory(prefix='triad-conflict-', dir=test_temp_root()) as td:
            home = Path(td).resolve() / 'home'
            prof = home / PROFILE_DESTINATION
            prof.parent.mkdir(parents=True)
            custom_bytes = b'{"name":"my-custom-profile"}\n'
            prof.write_bytes(custom_bytes)

            blocked = upgrade_triad(ROOT, home, apply=True)
            self.assertFalse(blocked['ok'])
            self.assertTrue(any(PROFILE_DESTINATION in c for c in blocked['conflicts']))
            self.assertEqual(prof.read_bytes(), custom_bytes)

            replaced = upgrade_triad(ROOT, home, apply=True, replace=True)
            self.assertTrue(replaced['ok'])
            self.assertEqual(json.loads(prof.read_text(encoding='utf-8'))['name'], 'global-default-triad')

            rb = rollback(home, replaced['transaction'], apply=True)
            self.assertTrue(rb['ok'])
            self.assertEqual(prof.read_bytes(), custom_bytes)

    def test_redirected_antigravity_skill_directory_is_rejected_before_writes(self):
        with tempfile.TemporaryDirectory(prefix='triad-link-', dir=test_temp_root()) as td:
            tdp = Path(td).resolve()
            home = tdp / 'home'
            outside = tdp / 'outside'
            outside.mkdir()
            ag_root = home / '.gemini/config/skills'
            ag_root.mkdir(parents=True)
            linked = ag_root / 'triad-orchestrator'
            try:
                linked.symlink_to(outside, target_is_directory=True)
            except OSError:
                with patch('triad_opt.link', side_effect=lambda p: Path(p) == linked):
                    with self.assertRaises(ValueError):
                        upgrade_triad(ROOT, home, apply=True, replace=True)
                return

            with self.assertRaises(ValueError):
                upgrade_triad(ROOT, home, apply=True, replace=True)
            self.assertEqual(list(outside.iterdir()), [])
            self.assertFalse((home / PROFILE_DESTINATION).exists())

    def test_portable_cli_upgrade_triad_preview_and_apply_e2e(self):
        with tempfile.TemporaryDirectory(prefix='triad-cli-', dir=test_temp_root()) as td:
            home = Path(td).resolve() / 'home'
            home.mkdir()
            prev = subprocess.run(
                [sys.executable, str(ROOT / 'scripts/portable.py'), 'upgrade-triad', '--home', str(home)],
                capture_output=True,
                text=True,
                check=True,
            )
            prev_json = json.loads(prev.stdout)
            self.assertTrue(prev_json['ok'])
            self.assertFalse(prev_json['apply'])

            app = subprocess.run(
                [sys.executable, str(ROOT / 'scripts/portable.py'), 'upgrade-triad', '--home', str(home), '--apply'],
                capture_output=True,
                text=True,
                check=True,
            )
            app_json = json.loads(app.stdout)
            self.assertTrue(app_json['ok'])
            self.assertTrue(app_json['apply'])
            self.assertIn('transaction', app_json)


if __name__ == '__main__':
    unittest.main()
