#!/usr/bin/env python3
"""Install pinned tool runtimes into the TARGET home; never run skill installers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import subprocess
import tarfile
import tempfile
import urllib.request
import zipfile

from common import (CONTEXT_MODE_MIN_NODE, CONTEXT_MODE_MIN_NODE_STR, command, context_mode_node_status,
                    dump, isolated_env, isolated_node_binary, link, private_path, sha)
from restore import load_snapshot

MCP_ENTRY_POINTS = {'@playwright/mcp': 'cli.js', '@upstash/context7-mcp': 'dist/index.js'}
PORTABLE_NODE_VERSION = '24.15.0'


def verify_context_mode_sums(pkg_dir):
    sums = pkg_dir / 'SHA256SUMS'
    if not sums.is_file():
        return False
    for raw in sums.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line:
            continue
        expected, rel = line.split(None, 1)
        rel = rel.lstrip('*')
        target = pkg_dir / rel
        if not target.is_file() or sha(target.read_bytes()) != expected.lower():
            return False
    return True


def _node_dist_archive():
    machine = platform.machine().lower()
    arch = 'arm64' if machine in {'arm64', 'aarch64'} else ('x64' if machine in {'x86_64', 'amd64'} else None)
    if not arch:
        raise ValueError('Unsupported CPU architecture for isolated Node.js runtime: ' + machine)
    if os.name == 'nt':
        return f'node-v{PORTABLE_NODE_VERSION}-win-{arch}.zip'
    if sys.platform == 'darwin':
        return f'node-v{PORTABLE_NODE_VERSION}-darwin-{arch}.tar.gz'
    return f'node-v{PORTABLE_NODE_VERSION}-linux-{arch}.tar.xz'


def ensure_context_mode_node(home, apply=True):
    status = context_mode_node_status(home)
    if status['ready'] or not apply:
        return status
    archive = _node_dist_archive()
    base_url = f'https://nodejs.org/dist/v{PORTABLE_NODE_VERSION}/'
    sums_text = urllib.request.urlopen(base_url + 'SHASUMS256.txt', timeout=30).read().decode('utf-8')
    expected = None
    for line in sums_text.splitlines():
        parts = line.strip().split()
        if len(parts) == 2 and parts[1] == archive:
            expected = parts[0].lower()
            break
    if not expected:
        raise ValueError('Official SHASUMS256.txt does not list ' + archive)
    dest = private_path(home, home / '.local/share/context-mode-portable/node')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='portable-node-') as tmp:
        tmp_path = Path(tmp)
        dl = tmp_path / archive
        with urllib.request.urlopen(base_url + archive, timeout=180) as resp, dl.open('wb') as out:
            hasher = hashlib.sha256()
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                hasher.update(chunk)
                out.write(chunk)
        if hasher.hexdigest().lower() != expected:
            raise ValueError('SHA-256 mismatch for downloaded Node.js runtime: ' + archive)
        extract_root = tmp_path / 'extract'
        extract_root.mkdir()
        if archive.endswith('.zip'):
            with zipfile.ZipFile(dl) as zf:
                zf.extractall(extract_root)
        else:
            with tarfile.open(dl) as tf:
                tf.extractall(extract_root)
        top = next(extract_root.iterdir())
        staging = dest.with_name('node.staging')
        if staging.exists():
            shutil.rmtree(staging)
        shutil.copytree(top, staging)
        if dest.exists():
            shutil.rmtree(dest)
        staging.rename(dest)
    after = context_mode_node_status(home)
    if not after['ready']:
        raise ValueError(f'Isolated Node.js runtime did not initialize at >= {CONTEXT_MODE_MIN_NODE_STR}')
    return after

def mcp_packages_ready(dependencies, expected, env):
    try:
        for name, version in expected.items():
            root = dependencies / name
            entry = root / MCP_ENTRY_POINTS[name]
            if not entry.is_file() or json.loads((root / 'package.json').read_text())['version'] != version:
                return False
            # Import the CLI to detect an interrupted/missing transitive dependency tree too.
            command(['node', str(entry), '--help'], env=env, timeout=30)
        return True
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return False

def install_plugin_dependencies(home):
    env = isolated_env(home)
    targets = [home / p for p in ['.config/opencode', '.opencode']]
    for target in targets:
        private_path(home, target)
        dependencies = private_path(home, target / 'node_modules')
        if dependencies.exists():
            for path in dependencies.rglob('*'):
                if link(path) and not path.resolve().is_relative_to(home):
                    raise ValueError('Dependency tree redirects outside target home')
    for target in targets:
        if (target / 'package-lock.json').is_file() and not (target / 'node_modules/@opencode-ai/plugin/package.json').is_file():
            command(['npm', 'ci', '--prefix', str(target), '--ignore-scripts', '--no-audit', '--no-fund'],
                    env=env, timeout=300)

def bootstrap(repo, home, apply=False, antigravity=False):
    manifest, _ = load_snapshot(repo)
    versions = manifest['dependencies']['installed_tools']
    if link(home):
        raise ValueError('Target home is redirected')
    home = home.resolve()
    prefix = home / '.local/share/opencode-portable/tools'
    current = prefix
    while current != home:
        if link(current):
            raise ValueError('Tool prefix is redirected')
        current = current.parent
    packages = [f'{name}@{version}' for name, version in sorted(versions.items())]
    import re
    if set(versions) - {'opencode-ai', 'ecc-universal', 'agent-browser', 'agent-desktop', 'ui-ux-pro-max-cli', 'context-mode'} or any(not re.fullmatch(r'\d+\.\d+\.\d+(?:-[a-zA-Z0-9.]+)?', v) for v in versions.values()):
        raise ValueError('Unexpected runtime package or version')
    report = {'ok': True, 'apply': apply, 'packages': packages,
        'prefix': '$HOME/.local/share/opencode-portable/tools',
        'skills_installed_or_updated': 0, 'required_commands': ['node', 'npm', 'git', 'python'],
        'node_context_mode': context_mode_node_status(home)}
    if antigravity and not manifest.get('antigravity'):
        raise ValueError('Snapshot has no Antigravity target; recapture it before installation')
    if manifest.get('antigravity'):
        report['antigravity'] = {'deployment': 'physical-files restored by the snapshot journal',
            'expected_skills': manifest['antigravity']['expected_skills']}
    if not apply:
        return report
    from verify import verify
    if not verify(repo, home)['ok']:
        raise ValueError('Restore and verify the snapshot before bootstrapping runtimes')
    for executable in ['node', 'npm', 'git']:
        if not shutil.which(executable):
            raise ValueError('Install prerequisite first: ' + executable)
    env = isolated_env(home)
    prefix.mkdir(parents=True, exist_ok=True)
    installed = prefix / 'node_modules'
    private_path(home, installed)
    if installed.exists():
        for path in installed.rglob('*'):
            if link(path) and not path.resolve().is_relative_to(home):
                raise ValueError('Runtime package tree redirects outside target home')
    up_to_date = all((installed / name / 'package.json').is_file() and
        json.loads((installed / name / 'package.json').read_text())['version'] == version for name, version in versions.items())
    if not up_to_date:
        command(['npm', 'install', '--prefix', str(prefix), '--save-exact', '--ignore-scripts',
                 '--no-audit', '--no-fund'] + packages, env=env, timeout=600)
        # OpenCode's own pinned postinstall chooses/copies its platform binary.
        # All other lifecycle scripts (including ECC lifecycle setup) remain disabled.
    package = json.loads((installed / 'opencode-ai/package.json').read_text())
    binary_path = installed / 'opencode-ai' / package['bin']['opencode']
    if not up_to_date or not binary_path.is_file():
        command(['npm', 'rebuild', '--prefix', str(prefix), 'opencode-ai'], env=env, timeout=180)
    if 'agent-desktop' in versions:
        desktop_cli = installed / '.bin' / ('agent-desktop.cmd' if os.name == 'nt' else 'agent-desktop')
        if not up_to_date or not desktop_cli.is_file():
            command(['npm', 'rebuild', '--prefix', str(prefix), 'agent-desktop'], env=env, timeout=180)
        desktop = json.loads(command([str(desktop_cli), 'version'], env=env, timeout=30).stdout)
        if not desktop.get('ok') or desktop['data']['version'] != versions['agent-desktop']:
            raise ValueError('Agent Desktop did not initialize at the pinned version')
    if 'context-mode' in versions:
        cm_pkg = installed / 'context-mode'
        if not verify_context_mode_sums(cm_pkg):
            raise ValueError('Context Mode package failed SHA256SUMS verification')
        report['node_context_mode'] = ensure_context_mode_node(home, apply=True)
        cm_node = str(isolated_node_binary(home)) if not report['node_context_mode']['system_meets_min'] else 'node'
        cm_ver = command([cm_node, str(cm_pkg / 'cli.mjs'), '--version'], env=env, timeout=30).stdout.strip()
        if cm_ver != versions['context-mode']:
            raise ValueError('Context Mode did not initialize at the pinned version')
        report['context_mode_version'] = cm_ver
    install_plugin_dependencies(home)
    mcp_prefix = private_path(home, home / '.local/share/codex-mcp')
    expected_mcp = manifest['dependencies'].get('codex_mcp', {})
    if expected_mcp:
        if set(expected_mcp) != {'@playwright/mcp', '@upstash/context7-mcp'}:
            raise ValueError('Unexpected Codex MCP runtime package')
        dependencies = private_path(home, mcp_prefix / 'node_modules')
        if dependencies.exists():
            for path in dependencies.rglob('*'):
                if link(path) and not path.resolve().is_relative_to(home):
                    raise ValueError('MCP dependency tree redirects outside target home')
        current_mcp = mcp_packages_ready(dependencies, expected_mcp, env)
        if not current_mcp:
            command(['npm', 'ci', '--prefix', str(mcp_prefix), '--ignore-scripts', '--no-audit', '--no-fund'],
                    env=env, timeout=600)
            if not mcp_packages_ready(dependencies, expected_mcp, env):
                raise ValueError('MCP runtimes did not initialize after installation')
        report['mcp_changed'] = not current_mcp
        report['browser_setup'] = 'Install Chromium with Playwright CLI; Linux browser system libraries require OS package installation.'
    if manifest.get('codex'):
        if shutil.which('codex'):
            # Only this isolated target's Codex config/cache may be changed; never the caller's.
            codex_home = private_path(home, home / '.codex')
            private_path(home, codex_home / 'plugins')
            config_file = codex_home / 'config.toml'
            if link(config_file):
                raise ValueError('Codex configuration is redirected')
            for path in codex_home.rglob('*'):
                if link(path) and not path.resolve().is_relative_to(home):
                    raise ValueError('Codex tree redirects outside target home')
            command(['codex', 'plugin', 'marketplace', 'add', str(home / '.local/share/ponytail')], env=env, timeout=120)
            command(['codex', 'plugin', 'add', 'ponytail@ponytail'], env=env, timeout=120)
            report['codex_plugin_installed'] = True
            cm_pkg = installed / 'context-mode'
            if 'context-mode' in versions and cm_pkg.is_dir():
                # Never auto-approve Codex hook trust; only register the pinned local plugin.
                command(['codex', 'plugin', 'marketplace', 'add', str(cm_pkg)], env=env, timeout=120)
                command(['codex', 'plugin', 'add', 'context-mode@context-mode'], env=env, timeout=120)
                report['codex_context_mode_plugin_installed'] = True
        else:
            report['codex_plugin_installed'] = False
            report['codex_setup'] = 'Install Codex, then run bootstrap again to register the captured local Ponytail and Context Mode marketplaces.'
    cm_pkg = installed / 'context-mode'
    if 'context-mode' in versions and cm_pkg.is_dir():
        if shutil.which('claude'):
            claude_home = private_path(home, home / '.claude')
            claude_home.mkdir(parents=True, exist_ok=True)
            for path in claude_home.rglob('*'):
                if link(path) and not path.resolve().is_relative_to(home):
                    raise ValueError('Claude tree redirects outside target home')
            command(['claude', 'plugin', 'marketplace', 'add', str(cm_pkg)], env=env, timeout=120)
            command(['claude', 'plugin', 'install', 'context-mode@context-mode'], env=env, timeout=120)
            report['claude_context_mode_plugin_installed'] = True
        else:
            report['claude_context_mode_plugin_installed'] = False
            report['claude_setup'] = 'Install Claude Code, then run bootstrap again to register the pinned local Context Mode plugin.'
    report['changed'] = not up_to_date
    report['path_directory'] = str(installed / '.bin')
    return report

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--home', type=Path, default=Path.home())
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--antigravity', action='store_true', help='Require physical Antigravity skills in the restored target')
    args = parser.parse_args()
    try:
        print(json.dumps(bootstrap(args.repo, args.home, args.apply, args.antigravity), indent=2))
    except Exception as error:
        print(json.dumps({'ok': False, 'error': str(error)}))
        sys.exit(1)
