#!/usr/bin/env python3
"""Non-destructive additive installer and verifier for Context Mode + filesystem-context.

Designed for upgrading an existing machine with customized live configs across Claude Code,
Codex, OpenCode, and Google Antigravity without clobbering user providers, credentials,
Roblox Studio MCP, ECC hooks, Ponytail, or hook-trust approvals.

Preview is the default (read-only). Use --apply to write files through a private
opencode-portable rollback journal so `portable.py rollback <tx> --apply` can undo every edit.
"""
import argparse
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid

from antigravity import require_physical_tree
from bootstrap import ensure_context_mode_node, verify_context_mode_sums
from common import (
    CONTEXT_MODE_SKILLS,
    CONTEXT_MODE_VERSION,
    command,
    contained,
    context_mode_node_status,
    isolated_node_binary,
    link,
    private_path,
    render,
    sha,
    strip_jsonc,
)
from restore import atomic_write, comparable, load_snapshot, make_alias, remove, rollback, state, state_root

ROUTING_HEADING = 'Context optimization'
ROUTING_BODY = """Use Context Mode (`ctx_execute`, `ctx_batch`, `ctx_index`, `ctx_search`, `ctx_resume`) and load `filesystem-context` on demand when work involves large tool or MCP outputs (such as Roblox Studio MCP responses, terrain raycast batches, coordinate arrays, large Luau scripts, or repetitive logs), files over ~16 KB, multi-iteration loops, or long sessions near compaction.

- Prefer local computation (`ctx_execute` / scripts) for large numeric or coordinate datasets; print only needed summaries, slices, and all errors, warnings, or validation failures with full numeric precision.
- Batch compatible read/inspection steps (`ctx_batch`) and offload large intermediate artifacts to scratch files (`filesystem-context`) instead of pasting raw payloads or regenerating identical Luau scripts/arrays in conversation history.
- Keep simple single-turn edits, small reads/commands, and short MCP calls direct—never add compression overhead when raw output is already small, and never reduce terrain resolution, visual detail, or validation scope to save tokens.
"""

INSTRUCTION_TARGETS = (
    ('.agents/AGENTS.md', '#'),
    ('.codex/AGENTS.md', '#'),
    ('.gemini/GEMINI.md', '#'),
    ('.claude/CLAUDE.md', '##'),
    ('.config/opencode/AGENTS.md', '##'),
)

MANAGED_SNAPSHOT_PREFIXES = (
    '.agents/skills/filesystem-context/',
    '.gemini/config/skills/filesystem-context/',
    '.config/opencode/skills/ctx-doctor/',
    '.config/opencode/skills/ctx-stats/',
    '.config/opencode/skills/ctx-upgrade/',
    '.gemini/config/skills/ctx-doctor/',
    '.gemini/config/skills/ctx-stats/',
    '.gemini/config/skills/ctx-upgrade/',
    '.local/share/context-mode-portable/',
)

MANAGED_SNAPSHOT_FILES = (
    '.gemini/config/hooks/context-mode-hook.mjs',
    '.gemini/config/portable.mcp_config.json',
    '.config/opencode/skill-source-licenses/filesystem-context-LICENSE',
    '.config/opencode/skill-source-licenses/context-mode-LICENSE',
)


def routing_section(level='#'):
    return f'{level} {ROUTING_HEADING}\n\n{ROUTING_BODY}'


def merge_instruction_markdown(existing_text, level='#'):
    """Append concise Context optimization section once, preserving existing formatting and line endings."""
    if re.search(r'(?im)^#{1,6}\s+Context optimization\s*$', existing_text):
        return existing_text, False
    eol = '\r\n' if '\r\n' in existing_text else '\n'
    section = routing_section(level).replace('\n', eol)
    if not existing_text:
        return section, True
    sep = '' if existing_text.endswith(eol + eol) else (eol if existing_text.endswith(eol) else eol + eol)
    return existing_text + sep + section, True


def desired_antigravity_hook(home):
    node_cmd = 'node'
    hook_script = (home / '.gemini/config/hooks/context-mode-hook.mjs').as_posix()
    return {
        'enabled': True,
        'SessionStart': [
            {
                'type': 'command',
                'command': f'{node_cmd} "{hook_script}" session-start',
                'timeout': 10,
            }
        ],
        'PreToolUse': [
            {
                'matcher': 'run_command|read_file',
                'hooks': [
                    {
                        'type': 'command',
                        'command': f'{node_cmd} "{hook_script}" pre-tool-use',
                        'timeout': 10,
                    }
                ],
            }
        ],
    }


def desired_antigravity_mcp(home):
    return {
        'command': 'node',
        'args': [(home / '.local/share/context-mode-portable/antigravity-mcp.mjs').as_posix()],
    }


def desired_opencode_mcp(home):
    return {
        'type': 'local',
        'command': [
            'node',
            (home / '.local/share/context-mode-portable/node24-run.mjs').as_posix(),
            (home / '.local/share/opencode-portable/tools/node_modules/context-mode/server.mjs').as_posix(),
            '--agent',
            'opencode',
        ],
        'enabled': True,
    }


def desired_opencode_plugin_entry(home):
    return (home / '.local/share/opencode-portable/tools/node_modules/context-mode').as_posix()


def _merge_json_entry(existing_bytes, updater, conflict_label, replace=False):
    """Apply an additive JSON update; return (new_bytes_or_None, conflict_or_None)."""
    if existing_bytes is None:
        doc = {}
    else:
        try:
            doc = strip_jsonc(existing_bytes.decode('utf-8-sig'))
        except Exception as err:
            return None, f'{conflict_label}: unreadable JSON/JSONC ({err})'
    if not isinstance(doc, dict):
        return None, f'{conflict_label}: top-level JSON is not an object'
    changed, conflict = updater(doc, replace)
    if conflict:
        return None, conflict
    if not changed:
        return None, None
    return (json.dumps(doc, indent=2, ensure_ascii=False) + '\n').encode('utf-8'), None


def plan_upgrade_context_opt(repo, home, replace=False):
    home = home.absolute()
    if link(home):
        raise ValueError('Target home must be a real directory')
    home = home.resolve()
    manifest, data = load_snapshot(repo)
    changes, conflicts = [], []

    # Verify Antigravity skill root & new physical skill folders are never symlinks/junctions.
    for skill in ('filesystem-context',) + CONTEXT_MODE_SKILLS:
        require_physical_tree(home, home / '.gemini/config/skills' / skill)

    # 1. Exact snapshot-managed files for the new optimization tools.
    selected_files = [
        record for record in manifest['files']
        if record['path'].startswith(MANAGED_SNAPSHOT_PREFIXES) or record['path'] in MANAGED_SNAPSHOT_FILES
    ]
    for record in selected_files:
        relative = record['path']
        path = contained(home, relative)
        before = state(path)
        payload = render(data[relative], home, relative)
        after = {'kind': 'file', 'sha256': sha(payload)}
        if comparable(before) == after:
            continue
        if before['kind'] not in {'absent', 'file'}:
            conflicts.append(relative + ': redirected file or directory')
        elif before['kind'] != 'absent' and not replace:
            conflicts.append(relative + ': differing existing file')
        mode = 0o755 if record['executable'] else 0o644
        after['mode'] = mode if os.name != 'nt' else 0o666
        changes.append({'path': relative, 'before': before, 'after': after, 'payload': payload, 'mode': mode})

    # 2. Claude Code skill directory for filesystem-context (physical copy if ~/.claude/skills uses physical dirs, else alias).
    claude_fs_rel = '.claude/skills/filesystem-context'
    claude_fs_dir = home / claude_fs_rel
    if claude_fs_dir.exists() and not link(claude_fs_dir) and claude_fs_dir.is_dir():
        # Existing physical directory: compare/update individual files cleanly.
        for record in manifest['files']:
            if record['path'].startswith('.agents/skills/filesystem-context/'):
                rel = claude_fs_rel + record['path'][len('.agents/skills/filesystem-context'):]
                p = contained(home, rel)
                before = state(p)
                payload = render(data[record['path']], home, rel)
                after = {'kind': 'file', 'sha256': sha(payload)}
                if comparable(before) == after:
                    continue
                if before['kind'] != 'absent' and not replace:
                    conflicts.append(rel + ': differing existing file')
                mode = 0o755 if record['executable'] else 0o644
                after['mode'] = mode if os.name != 'nt' else 0o666
                changes.append({'path': rel, 'before': before, 'after': after, 'payload': payload, 'mode': mode})
    else:
        # Check whether sibling skills in ~/.claude/skills are physical directories; match host convention.
        claude_root = home / '.claude/skills'
        siblings_physical = claude_root.is_dir() and any(
            c.is_dir() and not link(c) for c in claude_root.iterdir()
        )
        if siblings_physical:
            for record in manifest['files']:
                if record['path'].startswith('.agents/skills/filesystem-context/'):
                    rel = claude_fs_rel + record['path'][len('.agents/skills/filesystem-context'):]
                    p = contained(home, rel)
                    before = state(p)
                    payload = render(data[record['path']], home, rel)
                    after = {'kind': 'file', 'sha256': sha(payload)}
                    if comparable(before) == after:
                        continue
                    mode = 0o755 if record['executable'] else 0o644
                    after['mode'] = mode if os.name != 'nt' else 0o666
                    changes.append({'path': rel, 'before': before, 'after': after, 'payload': payload, 'mode': mode})
        else:
            p = contained(home, claude_fs_rel)
            target = contained(home, '.agents/skills/filesystem-context')
            before = state(p)
            after = {'kind': 'alias', 'target': str(target)}
            if comparable(before) != after:
                if before['kind'] != 'absent' and not replace:
                    conflicts.append(claude_fs_rel + ': differing existing alias/file')
                changes.append({'path': claude_fs_rel, 'before': before, 'after': after, 'alias_target': '.agents/skills/filesystem-context'})

    # 3. Additive concise routing rule in existing global instruction files (or create if absent).
    for relative, heading_level in INSTRUCTION_TARGETS:
        path = contained(home, relative)
        before = state(path)
        if before['kind'] not in {'absent', 'file'}:
            conflicts.append(relative + ': redirected file or directory')
            continue
        existing_text = path.read_text(encoding='utf-8') if before['kind'] == 'file' else ''
        merged_text, changed = merge_instruction_markdown(existing_text, heading_level)
        if not changed:
            continue
        payload = merged_text.encode('utf-8')
        after = {'kind': 'file', 'sha256': sha(payload), 'mode': 0o644 if os.name != 'nt' else 0o666}
        changes.append({'path': relative, 'before': before, 'after': after, 'payload': payload, 'mode': 0o644})

    # 4. Additive merge into ~/.gemini/config/hooks.json (preserve ecc-memory-vault & any user hooks).
    hooks_rel = '.gemini/config/hooks.json'
    hooks_path = contained(home, hooks_rel)
    hooks_before = state(hooks_path)
    if hooks_before['kind'] not in {'absent', 'file'}:
        conflicts.append(hooks_rel + ': redirected file or directory')
    else:
        want_hook = desired_antigravity_hook(home)

        def _upd_hooks(doc, allow_replace):
            cur = doc.get('context-mode')
            if cur == want_hook:
                return False, None
            if cur is not None and not allow_replace:
                return False, hooks_rel + ': differing existing context-mode hook'
            doc['context-mode'] = want_hook
            return True, None

        new_bytes, err = _merge_json_entry(
            hooks_path.read_bytes() if hooks_before['kind'] == 'file' else None,
            _upd_hooks,
            hooks_rel,
            replace,
        )
        if err:
            conflicts.append(err)
        elif new_bytes is not None:
            after = {'kind': 'file', 'sha256': sha(new_bytes), 'mode': 0o644 if os.name != 'nt' else 0o666}
            changes.append({'path': hooks_rel, 'before': hooks_before, 'after': after, 'payload': new_bytes, 'mode': 0o644})

    # 5. Additive merge into ~/.gemini/config/mcp_config.json (preserve Roblox_Studio, rea, context7, ecc, playwright, etc.).
    mcp_rel = '.gemini/config/mcp_config.json'
    mcp_path = contained(home, mcp_rel, include_rollback_only=True)
    mcp_before = state(mcp_path)
    if mcp_before['kind'] not in {'absent', 'file'}:
        conflicts.append(mcp_rel + ': redirected file or directory')
    elif mcp_before['kind'] == 'file' or (home / '.gemini/config').is_dir():
        want_mcp = desired_antigravity_mcp(home)

        def _upd_mcp(doc, allow_replace):
            servers = doc.setdefault('mcpServers', {})
            if not isinstance(servers, dict):
                return False, mcp_rel + ': mcpServers is not an object'
            cur = servers.get('context-mode')
            if cur == want_mcp:
                return False, None
            if cur is not None and not allow_replace:
                return False, mcp_rel + ': differing existing context-mode MCP entry'
            servers['context-mode'] = want_mcp
            return True, None

        new_bytes, err = _merge_json_entry(
            mcp_path.read_bytes() if mcp_before['kind'] == 'file' else None,
            _upd_mcp,
            mcp_rel,
            replace,
        )
        if err:
            conflicts.append(err)
        elif new_bytes is not None:
            after = {'kind': 'file', 'sha256': sha(new_bytes), 'mode': 0o644 if os.name != 'nt' else 0o666}
            changes.append({'path': mcp_rel, 'before': mcp_before, 'after': after, 'payload': new_bytes, 'mode': 0o644})

    # 6. Additive merge into ~/.config/opencode/opencode.jsonc (preserve all user providers, keys, models, MCPs, plugins).
    oc_rel = '.config/opencode/opencode.jsonc'
    oc_path = contained(home, oc_rel)
    oc_before = state(oc_path)
    if oc_before['kind'] == 'file':
        want_oc_mcp = desired_opencode_mcp(home)
        want_oc_plugin = desired_opencode_plugin_entry(home)

        def _upd_oc(doc, allow_replace):
            changed = False
            mcp_obj = doc.setdefault('mcp', {})
            if not isinstance(mcp_obj, dict):
                return False, oc_rel + ': mcp is not an object'
            cur_mcp = mcp_obj.get('context-mode')
            if cur_mcp != want_oc_mcp:
                if cur_mcp is not None and not allow_replace:
                    return False, oc_rel + ': differing existing mcp.context-mode entry'
                mcp_obj['context-mode'] = want_oc_mcp
                changed = True
            plugin_key = 'plugins' if ('plugins' in doc and 'plugin' not in doc) else 'plugin'
            plist = doc.get(plugin_key)
            if plist is None:
                doc[plugin_key] = [want_oc_plugin]
                changed = True
            elif not isinstance(plist, list):
                return False, f'{oc_rel}: {plugin_key} is not a list'
            else:
                norm_existing = [str(x).replace('\\', '/').lower() for x in plist]
                has_cm = any(
                    x == 'context-mode' or x.endswith('/context-mode') or x.endswith('/context-mode/opencode/plugin.js')
                    for x in norm_existing
                )
                if not has_cm:
                    plist.append(want_oc_plugin)
                    changed = True
                elif want_oc_plugin.lower() not in norm_existing:
                    if not allow_replace:
                        return False, f'{oc_rel}: differing existing context-mode entry in {plugin_key}'
                    doc[plugin_key] = [
                        x for x in plist
                        if not (str(x).replace('\\', '/').lower() == 'context-mode' or str(x).replace('\\', '/').lower().endswith('/context-mode'))
                    ] + [want_oc_plugin]
                    changed = True
            return changed, None

        new_bytes, err = _merge_json_entry(oc_path.read_bytes(), _upd_oc, oc_rel, replace)
        if err:
            conflicts.append(err)
        elif new_bytes is not None:
            after = {'kind': 'file', 'sha256': sha(new_bytes), 'mode': 0o644 if os.name != 'nt' else 0o666}
            changes.append({'path': oc_rel, 'before': oc_before, 'after': after, 'payload': new_bytes, 'mode': 0o644})
    elif oc_before['kind'] not in {'absent', 'file'}:
        conflicts.append(oc_rel + ': redirected file or directory')

    state_root(home)
    return manifest, changes, conflicts


def _host_env(home, isolated=False):
    if isolated:
        from common import isolated_env
        return isolated_env(home)
    env = os.environ.copy()
    env['HOME'] = str(home)
    env['USERPROFILE'] = str(home)
    env['CODEX_HOME'] = str(home / '.codex')
    env['CLAUDE_CONFIG_DIR'] = str(home / '.claude')
    env['CONTEXT_MODE_DATA_DIR'] = str(home / '.context-mode')
    return env


def install_context_mode_runtime_and_plugins(home, version=CONTEXT_MODE_VERSION, isolated=False):
    """Install pinned context-mode@version into portable prefix and register native Claude/Codex plugins without trusting hooks."""
    home = home.resolve()
    env = _host_env(home, isolated=isolated)
    prefix = private_path(home, home / '.local/share/opencode-portable/tools')
    prefix.mkdir(parents=True, exist_ok=True)
    installed = private_path(home, prefix / 'node_modules')
    cm_pkg = installed / 'context-mode'
    need_install = True
    if (cm_pkg / 'package.json').is_file():
        try:
            cur_ver = json.loads((cm_pkg / 'package.json').read_text(encoding='utf-8')).get('version')
            if cur_ver == version and verify_context_mode_sums(cm_pkg):
                need_install = False
        except (OSError, ValueError):
            need_install = True
    if need_install:
        command(
            ['npm', 'install', '--prefix', str(prefix), '--save-exact', '--ignore-scripts',
             '--no-audit', '--no-fund', f'context-mode@{version}'],
            env=env,
            timeout=300,
        )
    if not verify_context_mode_sums(cm_pkg):
        raise ValueError('context-mode package failed SHA256SUMS integrity check')
    node_status = ensure_context_mode_node(home, apply=True)
    cm_node = str(isolated_node_binary(home)) if not node_status['system_meets_min'] else 'node'
    detected_ver = command([cm_node, str(cm_pkg / 'cli.mjs'), '--version'], env=env, timeout=30).stdout.strip()
    if detected_ver != version:
        raise ValueError(f'Expected context-mode {version}, got {detected_ver}')

    result = {
        'context_mode_version': detected_ver,
        'runtime_changed': need_install,
        'node_context_mode': node_status,
        'package_dir': str(cm_pkg),
        'claude_plugin': {'installed': False},
        'codex_plugin': {'installed': False, 'hook_trust_auto_approved': False},
    }

    # Native Claude Code plugin registration (preserves existing ~/.claude/settings.json hooks and auth).
    if shutil.which('claude'):
        claude_home = private_path(home, home / '.claude')
        claude_home.mkdir(parents=True, exist_ok=True)
        command(['claude', 'plugin', 'marketplace', 'add', str(cm_pkg)], env=env, timeout=120)
        command(['claude', 'plugin', 'install', 'context-mode@context-mode'], env=env, timeout=120)
        result['claude_plugin'] = {'installed': True, 'plugin': 'context-mode@context-mode', 'native_hooks': True}
    else:
        result['claude_plugin'] = {'installed': False, 'reason': 'claude CLI not found on PATH'}

    # Native Codex plugin registration ONLY — NEVER auto-approves [hooks.state] trust!
    if shutil.which('codex'):
        codex_home = private_path(home, home / '.codex')
        codex_home.mkdir(parents=True, exist_ok=True)
        command(['codex', 'plugin', 'marketplace', 'add', str(cm_pkg)], env=env, timeout=120)
        command(['codex', 'plugin', 'add', 'context-mode@context-mode'], env=env, timeout=120)
        result['codex_plugin'] = {
            'installed': True,
            'plugin': 'context-mode@context-mode',
            'native_hooks': True,
            'hook_trust_auto_approved': False,
            'next_user_action': 'Review and trust context-mode hooks manually in Codex via /hooks.',
        }
    else:
        result['codex_plugin'] = {'installed': False, 'reason': 'codex CLI not found on PATH', 'hook_trust_auto_approved': False}

    return result


def upgrade_context_opt(repo, home, apply=False, replace=False, isolated=False):
    home = home.resolve()
    manifest, changes, conflicts = plan_upgrade_context_opt(repo, home, replace=replace)
    cm_version = manifest.get('dependencies', {}).get('installed_tools', {}).get('context-mode', CONTEXT_MODE_VERSION)
    report = {
        'ok': not conflicts,
        'apply': apply,
        'changes': len(changes),
        'conflicts': conflicts,
        'snapshot_id': manifest['snapshot_id'],
        'context_mode_version': cm_version,
        'node_context_mode': context_mode_node_status(home),
        'paths': [c['path'] for c in changes],
        'hook_trust_auto_approved': False,
    }
    if conflicts or not apply:
        return report

    if changes:
        root = state_root(home)
        transaction = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S') + '-' + uuid.uuid4().hex[:12]
        directory = private_path(home, root / 'transactions' / transaction)
        directory.mkdir(parents=True, mode=0o700)
        if os.name == 'nt':
            identity = subprocess.run(['whoami.exe', '/user', '/fo', 'csv', '/nh'], check=True,
                                      capture_output=True, text=True).stdout.strip()
            sid = next(csv.reader([identity]))[1]
            subprocess.run(['icacls.exe', str(directory), '/inheritance:r', '/grant:r',
                            '*' + sid + ':(OI)(CI)F'], check=True, capture_output=True, text=True)
        else:
            directory.chmod(0o700)
        journal = {
            'schema': 'opencode-portable-transaction/v1',
            'id': transaction,
            'home': str(home),
            'snapshot_id': manifest['snapshot_id'],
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
                if 'alias_target' in change:
                    temporary = path.with_name(path.name + '.portable-link-' + uuid.uuid4().hex)
                    make_alias(temporary, home / change['alias_target'])
                    try:
                        stored = next(r for r in journal['changes'] if r['path'] == relative)
                        stored['owned_intermediate'] = {'kind': 'absent'}
                        atomic_write(journal_path, (json.dumps(journal, indent=2) + '\n').encode())
                        remove(path)
                        os.replace(temporary, path)
                    finally:
                        if link(temporary):
                            remove(temporary)
                else:
                    atomic_write(path, change['payload'], change['mode'])
            journal['status'] = 'complete'
            atomic_write(journal_path, (json.dumps(journal, indent=2) + '\n').encode())
        except BaseException:
            rollback(home, transaction, apply=True)
            raise
        report['transaction'] = transaction

    report['runtime'] = install_context_mode_runtime_and_plugins(home, version=cm_version, isolated=isolated)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--home', type=Path, default=Path.home())
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--replace', action='store_true')
    parser.add_argument('--isolated', action='store_true')
    args = parser.parse_args()
    try:
        report = upgrade_context_opt(args.repo.resolve(), args.home, apply=args.apply, replace=args.replace, isolated=args.isolated)
    except (ValueError, OSError, subprocess.SubprocessError) as err:
        print(json.dumps({'ok': False, 'error': str(err)}, indent=2))
        return 1
    print(json.dumps(report, indent=2))
    return 0 if report.get('ok') else 1


if __name__ == '__main__':
    sys.exit(main())
