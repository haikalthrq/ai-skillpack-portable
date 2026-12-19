"""Claude Code's skill folder and OpenCode's skill discovery must stay separate."""
import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import claude_port
import portable
from common import OPENCODE_SKILL_PATHS, TOKEN, isolated_env, link, strip_jsonc, test_temp_root
from restore import load_snapshot, plan_restore, remove, restore
from verify import verify

FLAG = 'OPENCODE_DISABLE_CLAUDE_CODE_SKILLS'


class ConfigTests(unittest.TestCase):
    def test_snapshot_config_skips_claude_and_names_ponytail(self):
        manifest, data = load_snapshot(ROOT)
        paths = strip_jsonc(data['.config/opencode/opencode.jsonc'].decode('utf-8'))['skills']['paths']
        self.assertEqual(paths, [TOKEN + '/' + p for p in OPENCODE_SKILL_PATHS])
        self.assertFalse([p for p in paths if '.claude' in p])
        self.assertIn('.local/share/ponytail/skills/ponytail/SKILL.md', data)
        # Every discovered skill must still be reachable without the Claude folder.
        reachable = {d['name'] for d in manifest['definitions'] if d['path'].startswith(tuple(p + '/' for p in OPENCODE_SKILL_PATHS))}
        self.assertEqual({s['name'] for s in manifest['skills'] if not s['builtin']} - reachable, set())

    def test_verification_environment_sets_flag(self):
        with mock.patch.dict(os.environ, {FLAG: '0'}):
            self.assertEqual(isolated_env(Path.home())[FLAG], '1')

    def test_run_sets_flag_but_respects_an_explicit_value(self):
        with tempfile.TemporaryDirectory(dir=test_temp_root()) as temp:
            package = Path(temp) / '.local/share/opencode-portable/tools/node_modules/opencode-ai/package.json'
            package.parent.mkdir(parents=True)
            package.write_text('{"bin": {"opencode": "bin/opencode"}}', encoding='utf-8')
            for preset, expected in ((None, '1'), ('0', '0')):
                env = {k: v for k, v in os.environ.items() if k != FLAG}
                if preset is not None:
                    env[FLAG] = preset
                with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(subprocess, 'call', return_value=0) as call, \
                        mock.patch.object(sys, 'argv', ['portable.py', 'run', '--home', temp, '--', 'models']):
                    self.assertEqual(portable.main(), 0)
                self.assertEqual(call.call_args.kwargs['env'][FLAG], expected)


class InstalledPortTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='claude-split-', dir=test_temp_root())
        cls.home = Path(cls.temp.name).resolve() / 'h'
        cls.home.mkdir()
        assert restore(ROOT, cls.home, apply=True)['ok']
        with contextlib.redirect_stdout(io.StringIO()):
            claude_port.main(['--out', str(cls.home.parent / 'port')])
        cls.skills = cls.home / '.claude/skills'
        for entry in list(cls.skills.iterdir()):  # links are removed, never followed
            if link(entry):
                remove(entry)
            else:
                shutil.rmtree(entry)
        shutil.copytree(cls.home.parent / 'port/skills', cls.skills, dirs_exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_installed_claude_copies_are_not_drift_or_overwritten(self):
        report = verify(ROOT, self.home)
        self.assertEqual(report['errors'], [])
        self.assertTrue(report['ok'])
        self.assertEqual(report['claude_port_skills_installed'], 51)
        for replace in (False, True):
            self.assertEqual(plan_restore(ROOT, self.home, replace)[1:], ([], []))

    def test_modified_or_incomplete_copy_is_still_reported(self):
        for name, change in (('impeccable', lambda p: p.write_bytes(p.read_bytes() + b'edited\n')), ('agent-browser', Path.unlink)):
            target = self.skills / name / 'SKILL.md'
            original = target.read_bytes()
            try:
                change(target)
                report = verify(ROOT, self.home)
                self.assertFalse(report['ok'], name)
                self.assertEqual(report['claude_port_skills_installed'], 50)
                drift = report['errors'][0]['restored_drift']
                self.assertTrue(drift and all(p.startswith('.claude/skills/' + name) for p in drift), drift)
            finally:
                target.write_bytes(original)

    def test_drift_outside_claude_skills_is_still_reported(self):
        target = self.home / '.claude/CLAUDE.md'
        original = target.read_bytes()
        try:
            target.write_bytes(original + b'edited\n')
            self.assertEqual(verify(ROOT, self.home)['errors'][0]['restored_drift'], ['.claude/CLAUDE.md'])
        finally:
            target.write_bytes(original)


if __name__ == '__main__':
    unittest.main()
