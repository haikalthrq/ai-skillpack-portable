#!/usr/bin/env python3
"""Non-destructive additive installer for TRIAD-Orchestration across all 4 harnesses.

Installs physical copies of the pinned `triad-orchestrator` skill (`SKILL.md`), MIT license,
default profile (`~/.config/triad/default.profile.json`), cross-platform `triad` CLI shim
(`~/.local/bin/triad` and on Windows `~/.local/bin/triad.cmd`), and concise additive
`TRIAD orchestration` global rules across Antigravity, Claude Code, Codex, and OpenCode.

Preserves the 44-core snapshot baseline and never modifies user providers, credentials, MCPs,
hooks, or existing custom configs. Preview is default (read-only); `--apply` writes through
the private opencode-portable rollback journal so `portable.py rollback <tx> --apply` undoes
every change deterministically.
"""
import argparse
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid

from antigravity import require_physical_tree
from common import (
    TRIAD_COMMIT,
    TRIAD_REPO,
    TRIAD_SKILL_SHA256,
    contained,
    link,
    private_path,
    sha,
)
from restore import atomic_write, comparable, rollback, state, state_root

TRIAD_RULE_HEADING = 'TRIAD orchestration'
TRIAD_RULE_BODY = (
    'For multi-file, architectural, or non-trivial engineering work (or when explicitly requested), '
    'use the `triad-orchestrator` skill (`~/.agents/skills/triad-orchestrator/SKILL.md`) and the '
    'global `triad` CLI (`~/.local/bin/triad`) to coordinate a single-writer Builder CLI and an '
    'isolated read-only cross-family Reviewer CLI. Skip TRIAD for trivial/mechanical edits (<=10 '
    'lines), pure Q&A, or when already running inside a TRIAD Builder/Reviewer session. Prefer a '
    'repo-local profile (`.runtime/triad*.profile.json` or `.triad/profile.json`) when present; '
    'otherwise fall back automatically to `~/.config/triad/default.profile.json`.'
)

SKILL_DESTINATIONS = (
    '.agents/skills/triad-orchestrator/SKILL.md',
    '.gemini/config/skills/triad-orchestrator/SKILL.md',
    '.claude/skills/triad-orchestrator/SKILL.md',
    '.codex/skills/triad-orchestrator/SKILL.md',
)

LICENSE_DESTINATION = '.config/opencode/skill-source-licenses/triad-orchestration-LICENSE'
PROFILE_DESTINATION = '.config/triad/default.profile.json'

INSTRUCTION_TARGETS = (
    ('.agents/AGENTS.md', '#'),
    ('.codex/AGENTS.md', '#'),
    ('.gemini/GEMINI.md', '#'),
    ('.claude/CLAUDE.md', '##'),
    ('.config/opencode/AGENTS.md', '##'),
)


def merge_triad_instruction_markdown(existing_text, level='#'):
    """Idempotently append concise TRIAD orchestration section, preserving line endings."""
    if re.search(rf'(?im)^#{{1,6}}\s+{re.escape(TRIAD_RULE_HEADING)}\s*$', existing_text):
        return existing_text, False
    eol = '\r\n' if '\r\n' in existing_text else '\n'
    section = f'{level} {TRIAD_RULE_HEADING}{eol}{eol}{TRIAD_RULE_BODY}{eol}'
    if not existing_text:
        return section, True
    sep = '' if existing_text.endswith(eol + eol) else (eol if existing_text.endswith(eol) else eol + eol)
    return existing_text + sep + section, True


def _render_posix_cli_shim(triad_root_expr):
    return (
        '#!/usr/bin/env python3\n'
        '"""Global TRIAD-Orchestration CLI shim installed by ai-skillpack-portable."""\n'
        'import os\n'
        'import pathlib\n'
        'import subprocess\n'
        'import sys\n\n'
        f'DEFAULT_ROOT = {triad_root_expr}\n'
        'TRIAD_ROOT = pathlib.Path(os.environ.get("TRIAD_HOME") or DEFAULT_ROOT).expanduser()\n'
        'ORCHESTRATOR = TRIAD_ROOT / "core" / "orchestrator.py"\n'
        'if not ORCHESTRATOR.is_file():\n'
        '    sys.stderr.write(\n'
        '        f"TRIAD engine not found at {ORCHESTRATOR}. "\n'
        '        "Clone https://github.com/haikalthrq/TRIAD-Orchestration or set TRIAD_HOME.\\n"\n'
        '    )\n'
        '    raise SystemExit(2)\n'
        'PYTHON_EXE = os.environ.get("TRIAD_PYTHON") or sys.executable\n'
        'raise SystemExit(subprocess.call([PYTHON_EXE, str(ORCHESTRATOR), *sys.argv[1:]]))\n'
    ).encode('utf-8')


def _render_windows_cmd_shim(triad_root_win):
    return (
        '@echo off\r\n'
        'setlocal\r\n'
        f'if "%TRIAD_HOME%"=="" set "TRIAD_HOME={triad_root_win}"\r\n'
        'if not exist "%TRIAD_HOME%\\core\\orchestrator.py" (\r\n'
        '  echo TRIAD engine not found at "%TRIAD_HOME%\\core\\orchestrator.py". Set TRIAD_HOME or clone TRIAD-Orchestration. 1>&2\r\n'
        '  exit /b 2\r\n'
        ')\r\n'
        'if "%TRIAD_PYTHON%"=="" set "TRIAD_PYTHON=python"\r\n'
        '"%TRIAD_PYTHON%" "%TRIAD_HOME%\\core\\orchestrator.py" %*\r\n'
        'exit /b %ERRORLEVEL%\r\n'
    ).encode('utf-8')


def load_pinned_triad_assets(repo):
    """Load and SHA-256-verify pinned TRIAD skill, default profile, and MIT license."""
    repo = Path(repo).resolve()
    skill_path = repo / 'scripts/assets/triad-orchestrator/SKILL.md'
    profile_path = repo / 'scripts/assets/triad-default.profile.json'
    license_path = repo / 'licenses/triad-orchestration-MIT.txt'
    for required in (skill_path, profile_path, license_path):
        if not required.is_file():
            raise ValueError(f'Missing pinned TRIAD asset: {required.relative_to(repo).as_posix()}')
    skill_bytes = skill_path.read_bytes()
    actual_sha = sha(skill_bytes)
    if actual_sha != TRIAD_SKILL_SHA256:
        raise ValueError(
            f'Pinned TRIAD SKILL.md SHA-256 mismatch: expected {TRIAD_SKILL_SHA256}, got {actual_sha}'
        )
    profile_bytes = profile_path.read_bytes()
    json.loads(profile_bytes.decode('utf-8'))
    license_bytes = license_path.read_bytes()
    return {
        'skill': skill_bytes,
        'profile': profile_bytes,
        'license': license_bytes,
    }


def _plan_file(home, relative, payload, mode, changes, conflicts, replace=False, include_rollback_only=False):
    path = contained(home, relative, include_rollback_only=include_rollback_only)
    if relative.startswith('.gemini/config/skills/'):
        require_physical_tree(home, path.parent)
    before = state(path)
    if before['kind'] not in {'absent', 'file'}:
        conflicts.append(relative + ': redirected or non-file destination')
        return
    if before['kind'] == 'file' and before['sha256'] == sha(payload):
        if os.name == 'nt' or mode != 0o755 or bool(before.get('mode', 0) & 0o100):
            return
    if before['kind'] == 'file' and not replace:
        conflicts.append(relative + ': differing existing file (pass --replace to overwrite)')
        return
    effective_mode = mode if os.name != 'nt' else 0o666
    after = {'kind': 'file', 'sha256': sha(payload), 'mode': effective_mode}
    changes.append({
        'path': relative,
        'before': before,
        'after': after,
        'payload': payload,
        'mode': mode,
    })


def plan_upgrade_triad(
    repo,
    home,
    *,
    replace=False,
    triad_root=None,
    with_cli=True,
    with_rules=True,
    is_windows=None,
):
    """Build a read-only additive plan for TRIAD skill copies, CLI shim, profile, and rules."""
    if link(home):
        raise ValueError('Target home must be a real directory')
    home = home.resolve()
    assets = load_pinned_triad_assets(repo)
    win = (os.name == 'nt') if is_windows is None else is_windows

    changes, conflicts = [], []

    # 1. Physical skill copies across all 4 harnesses (never symlinks/junctions).
    for relative in SKILL_DESTINATIONS:
        _plan_file(home, relative, assets['skill'], 0o644, changes, conflicts, replace=replace)

    # 2. MIT source license copy.
    _plan_file(home, LICENSE_DESTINATION, assets['license'], 0o644, changes, conflicts, replace=replace)

    # 3. Default global profile (~/.config/triad/default.profile.json); never overwrites without --replace.
    _plan_file(
        home,
        PROFILE_DESTINATION,
        assets['profile'],
        0o644,
        changes,
        conflicts,
        replace=replace,
        include_rollback_only=True,
    )

    # 4. Cross-platform CLI shim (~/.local/bin/triad + Windows ~/.local/bin/triad.cmd).
    if with_cli:
        if triad_root:
            resolved_root = str(Path(triad_root).expanduser())
            posix_expr = f'pathlib.Path({resolved_root!r})'
            win_root = resolved_root
        else:
            posix_expr = 'pathlib.Path.home() / "projects" / "TRIAD-Orchestration"'
            win_root = r'%USERPROFILE%\projects\TRIAD-Orchestration'

        _plan_file(
            home,
            '.local/bin/triad',
            _render_posix_cli_shim(posix_expr),
            0o755,
            changes,
            conflicts,
            replace=replace,
            include_rollback_only=True,
        )
        if win:
            _plan_file(
                home,
                '.local/bin/triad.cmd',
                _render_windows_cmd_shim(win_root),
                0o644,
                changes,
                conflicts,
                replace=replace,
                include_rollback_only=True,
            )

    # 5. Additive global instruction routing (preserves all existing rules & line endings).
    if with_rules:
        for relative, heading_level in INSTRUCTION_TARGETS:
            path = contained(home, relative)
            before = state(path)
            if before['kind'] not in {'absent', 'file'}:
                conflicts.append(relative + ': redirected file or directory')
                continue
            existing_text = path.read_text(encoding='utf-8') if before['kind'] == 'file' else ''
            merged_text, changed = merge_triad_instruction_markdown(existing_text, heading_level)
            if not changed:
                continue
            payload = merged_text.encode('utf-8')
            effective_mode = 0o644 if os.name != 'nt' else 0o666
            after = {'kind': 'file', 'sha256': sha(payload), 'mode': effective_mode}
            changes.append({
                'path': relative,
                'before': before,
                'after': after,
                'payload': payload,
                'mode': 0o644,
            })

    state_root(home)
    return changes, conflicts


def upgrade_triad(
    repo,
    home,
    *,
    apply=False,
    replace=False,
    triad_root=None,
    with_cli=True,
    with_rules=True,
    is_windows=None,
):
    """Preview (default) or apply rollback-protected additive TRIAD global setup."""
    home = home.resolve()
    changes, conflicts = plan_upgrade_triad(
        repo,
        home,
        replace=replace,
        triad_root=triad_root,
        with_cli=with_cli,
        with_rules=with_rules,
        is_windows=is_windows,
    )
    report = {
        'ok': not conflicts,
        'apply': apply,
        'changes': len(changes),
        'conflicts': conflicts,
        'triad_repo': TRIAD_REPO,
        'triad_commit': TRIAD_COMMIT,
        'triad_skill_sha256': TRIAD_SKILL_SHA256,
        'paths': [c['path'] for c in changes],
    }
    if conflicts or not apply or not changes:
        return report

    root = state_root(home)
    transaction = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S') + '-' + uuid.uuid4().hex[:12]
    directory = private_path(home, root / 'transactions' / transaction)
    directory.mkdir(parents=True, mode=0o700)
    if os.name == 'nt':
        identity = subprocess.run(
            ['whoami.exe', '/user', '/fo', 'csv', '/nh'],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        sid = next(csv.reader([identity]))[1]
        subprocess.run(
            ['icacls.exe', str(directory), '/inheritance:r', '/grant:r', '*' + sid + ':(OI)(CI)F'],
            check=True,
            capture_output=True,
            text=True,
        )
    else:
        directory.chmod(0o700)

    journal = {
        'schema': 'opencode-portable-transaction/v1',
        'id': transaction,
        'home': str(home),
        'snapshot_id': f'triad-{TRIAD_COMMIT[:12]}',
        'status': 'prepared',
        'changes': [],
    }
    for change in changes:
        record = {k: v for k, v in change.items() if k not in {'payload', 'mode'}}
        path = home / change['path']
        if record['before']['kind'] == 'file':
            digest = record['before']['sha256']
            original_bytes = path.read_bytes()
            if sha(original_bytes) != digest:
                raise ValueError('Destination changed during journal backup: ' + change['path'])
            atomic_write(directory / digest, original_bytes)
            record['backup_blob'] = digest
        journal['changes'].append(record)
    journal_path = directory / 'journal.json'
    atomic_write(journal_path, (json.dumps(journal, indent=2) + '\n').encode())

    try:
        for change in changes:
            relative = change['path']
            path = contained(home, relative, include_rollback_only=True)
            if comparable(state(path)) != comparable(change['before']):
                raise ValueError('Destination changed during upgrade: ' + relative)
            atomic_write(path, change['payload'], change['mode'])
        journal['status'] = 'complete'
        atomic_write(journal_path, (json.dumps(journal, indent=2) + '\n').encode())
    except BaseException:
        rollback(home, transaction, apply=True)
        raise

    report['transaction'] = transaction
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--home', type=Path, default=Path.home())
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--replace', action='store_true')
    parser.add_argument('--triad-root', default=None, help='Optional path to local TRIAD-Orchestration checkout')
    parser.add_argument('--no-cli', action='store_true', help='Skip installing ~/.local/bin/triad shim')
    parser.add_argument('--no-rules', action='store_true', help='Skip appending TRIAD section to global instruction files')
    args = parser.parse_args()
    try:
        report = upgrade_triad(
            args.repo.resolve(),
            args.home,
            apply=args.apply,
            replace=args.replace,
            triad_root=args.triad_root,
            with_cli=not args.no_cli,
            with_rules=not args.no_rules,
        )
    except (ValueError, OSError, subprocess.SubprocessError) as err:
        print(json.dumps({'ok': False, 'error': str(err)}, indent=2))
        return 1
    print(json.dumps(report, indent=2))
    return 0 if report.get('ok') else 1


if __name__ == '__main__':
    sys.exit(main())
