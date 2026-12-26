"""Small shared primitives: containment, integrity, portable text and isolation."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tempfile
import shutil

TOKEN = '__PORTABLE_HOME__'
CONTEXT_MODE_VERSION = '2.2.21'
CONTEXT_MODE_MIN_NODE = (24, 15, 0)
CONTEXT_MODE_MIN_NODE_STR = '24.15.0'
CONTEXT_MODE_GIT_TAG = 'v2.2.21'
CONTEXT_MODE_GIT_COMMIT = '3569aa297b9d09cebb5c5597d2105301771a5017'
CONTEXT_MODE_NPM_INTEGRITY = 'sha512-yRYf8ME0gXKamwHxOdRZiFvcA1x7dbvqEvx+c3WalYoE7yYTRbPC6Bmw1IhDS15Gh5Ikd0Oy0Y4uB/BGT8l8JQ=='
FILESYSTEM_CONTEXT_REPO = 'https://github.com/muratcankoylan/Agent-Skills-for-Context-Engineering'
FILESYSTEM_CONTEXT_COMMIT = '9f062cad10b9d2d46c0aa4206b025be6bb5a85b1'
TRIAD_REPO = 'https://github.com/haikalthrq/TRIAD-Orchestration'
TRIAD_COMMIT = '051fe585ce0b740c781fca17dcd6a955abb6c2f9'
TRIAD_SKILL_SHA256 = '152633be6f424eb359dcfd890d85a5253102c094a3b4da06bf674d53af90b51d'
OPTIMIZATION_SKILLS = ('filesystem-context',)
PONYTAIL_SKILLS = ('ponytail', 'ponytail-audit', 'ponytail-debt', 'ponytail-gain', 'ponytail-help', 'ponytail-review')
CONTEXT_MODE_SKILLS = ('ctx-doctor', 'ctx-stats', 'ctx-upgrade')
SKILL_ROOTS = ['.agents/skills', '.claude/skills', '.config/opencode/skills', '.opencode/skills',
               '.codex/skills', '.gemini/skills', '.gemini/config/skills', '.cline/skills',
               '.local/share/ponytail/skills']
# OpenCode scans these only. `.claude/skills` belongs to Claude Code and may hold claude_port.py copies
# with the same names; scanning it makes OpenCode pick either copy at random. The Ponytail path is explicit
# because its OpenCode 1 plugin does not register skills in OpenCode 2.
OPENCODE_SKILL_PATHS = ['.agents/skills', '.config/opencode/skills', '.local/share/ponytail/skills', '.opencode/skills']
# OpenCode also scans ~/.claude/skills on its own unless this is set; dropping the path is not enough.
OPENCODE_SPLIT_ENV = {'OPENCODE_DISABLE_CLAUDE_CODE_SKILLS': '1'}
TREE_ROOTS = SKILL_ROOTS + ['.config/opencode/commands', '.config/opencode/command',
    '.config/opencode/agents', '.config/opencode/agent', '.config/opencode/plugins',
    '.config/opencode/plugin', '.config/opencode/skill-source-licenses',
    '.opencode/commands', '.opencode/agents', '.opencode/plugins', '.opencode/.opencode/plugins',
    '.local/share/opencode-portable/ecc-runtime', '.local/share/ponytail',
    '.local/share/context-mode-portable']
SAFE_FILES = ['.config/opencode/AGENTS.md', '.config/opencode/opencode.jsonc',
    '.config/opencode/opencode.json', '.config/opencode/package.json', '.config/opencode/package-lock.json',
    '.opencode/opencode.json', '.opencode/package.json', '.opencode/package-lock.json',
    '.opencode/opencode-codex-identity-plugin.ts', '.agents/AGENTS.md', '.agents/.skill-lock.json',
    '.config/opencode/selected-skills-installation.json',
    '.local/state/opencode/model.json', '.config/opencode/tui.json',
    '.claude/CLAUDE.md', '.codex/AGENTS.md', '.gemini/GEMINI.md',
    '.gemini/config/hooks.json', '.gemini/config/hooks/ecc-vault-hook.mjs',
    '.gemini/config/hooks/context-mode-hook.mjs',
    '.gemini/config/portable.mcp_config.json',
    '.claude/hooks/ecc-vault-hook.mjs', '.claude/portable.hooks.json',
    '.config/cross-harness-memory/runtime.json',
    '.codex/portable.config.toml', '.local/share/codex-mcp/package.json', '.local/share/codex-mcp/package-lock.json']
ROLLBACK_ONLY_FILES = {
    '.gemini/config/mcp_config.json',
    '.config/triad/default.profile.json',
    '.local/bin/triad',
    '.local/bin/triad.cmd',
}
DENIED_NAMES = {'auth.json', '.npmrc', '.pypirc', '.git-credentials', 'credentials.json',
    'credentials', 'cookies.json', 'session.json', 'tokens.json', 'token.json',
    'storage-state.json', 'storage_state.json', 'storagestate.json', 'auth-state.json',
    'cookies.txt', 'cookiejar.txt', 'cookie-jar.txt'}
SKIP_DIRS = {'node_modules', '.git', '__pycache__', '.cache', '.pytest_cache'}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

def link(path):
    if path.is_symlink():
        return True
    if os.name == 'nt':
        try:
            return bool(getattr(path.lstat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
        except FileNotFoundError:
            return False
    return False

def allowed(relative, include_rollback_only=False):
    if include_rollback_only and relative in ROLLBACK_ONLY_FILES:
        return True
    return relative in SAFE_FILES or any(relative.startswith(root + '/') for root in TREE_ROOTS)

def logical(relative, include_rollback_only=False):
    if not isinstance(relative, str) or not relative:
        raise ValueError('Invalid logical path')
    p = PurePosixPath(relative)
    if p.is_absolute() or '\\' in relative:
        raise ValueError('Invalid logical path')
    if any(x in {'', '.', '..'} or ':' in x for x in relative.split('/')) or not allowed(relative, include_rollback_only=include_rollback_only):
        raise ValueError('Path outside the migration allowlist: ' + relative)
    return relative

def contained(home, relative, follow_leaf=False, include_rollback_only=False):
    logical(relative, include_rollback_only=include_rollback_only)
    destination = home / relative
    current = destination if follow_leaf else destination.parent
    while current != home:
        if link(current):
            raise ValueError('Refusing a redirected parent: ' + relative)
        if current.exists() and not current.is_dir():
            raise ValueError('Destination parent is a file: ' + relative)
        current = current.parent
        if not current.is_relative_to(home):
            raise ValueError('Destination escapes home')
    return destination

def private_path(home, path):
    if not path.is_relative_to(home):
        raise ValueError('Private state escapes home')
    current = path
    while current != home:
        if link(current):
            raise ValueError('Private state is redirected')
        if current.exists() and not current.is_dir():
            raise ValueError('Private state parent is a file')
        current = current.parent
    return path

def blocked(path):
    name = path.name.lower()
    return name in DENIED_NAMES or name.startswith('.env') or path.suffix.lower() in {'.pem', '.key', '.p12', '.pfx', '.db', '.sqlite', '.sqlite3'}

def portable_bytes(data, home):
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        return data, []
    mappings = [(str(home).replace('\\', '\\\\'), TOKEN), (home.as_posix(), TOKEN), (str(home), TOKEN)]
    changed = []
    if home.as_uri() in text:
        text = text.replace(home.as_uri(), 'file:///' + TOKEN)
        changed.append('home-rebase')
    project_pattern = r'file:///[a-zA-Z]:/[^)\r\n"<>]*?/RINGKAS(?=/)'
    if re.search(project_pattern, text):
        text = re.sub(project_pattern, 'file:///' + TOKEN + '/Projects/RINGKAS', text)
        changed.append('project-rebase:ringkas')
    for original, replacement in sorted(set(mappings), key=lambda x: -len(x[0])):
        if original and original in text:
            text = text.replace(original, replacement)
            changed.append('home-rebase')
    # Normalise remaining separators inside rebased path segments, including JSON escapes.
    def clean(match):
        segment = match.group(0)
        # Keep an odd trailing backslash intact when it escapes a following quote (e.g. JSON \").
        trailing = '\\' if (len(segment) - len(segment.rstrip('\\'))) % 2 == 1 else ''
        if trailing:
            segment = segment[:-1]
        return segment.replace('\\\\', '/').replace('\\', '/') + trailing
    text = re.sub(TOKEN + r'[^\n\r"\'<>`]*', clean, text)
    return text.encode('utf-8'), sorted(set(changed))

def render(data, home, relative):
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        return data
    text = text.replace('file:///' + TOKEN, home.as_uri())
    # Older POSIX captures consumed the third slash with the absolute home prefix.
    text = text.replace('file://' + TOKEN, home.as_uri())
    text = text.replace(TOKEN, home.as_posix())
    if os.name != 'nt' and relative == '.opencode/plugins/dcg-guard.js':
        text = text.replace('.split(";")', '.split(process.platform === "win32" ? ";" : ":")')
    return text.encode('utf-8')

def command(args, **kwargs):
    if args[0] in {'codex', 'claude'}:
        args = [shutil.which(args[0]) or args[0]] + args[1:]
    if os.name == 'nt' and args[0] in {'opencode', 'npm', 'npx', 'git', 'gh', 'agent-browser', 'uipro', 'ecc', 'context-mode'}:
        executable = args[0] + ('.exe' if args[0] in {'git', 'gh'} else '.cmd')
        args = [executable] + args[1:]
    options = {'check': True, 'text': True, 'encoding': 'utf-8'}
    if 'stdout' in kwargs:
        options['stderr'] = subprocess.PIPE
    else:
        options['capture_output'] = True
    return subprocess.run(args, **options, **kwargs)


def parse_node_version(raw):
    match = re.search(r'(\d+)\.(\d+)\.(\d+)', str(raw or ''))
    return tuple(int(part) for part in match.groups()) if match else None


def detect_node_version(executable='node'):
    binary = shutil.which(executable) if executable == 'node' else str(executable)
    if not binary or not Path(binary).exists():
        return None, None
    try:
        out = subprocess.run([binary, '-v'], check=True, capture_output=True, text=True, encoding='utf-8', timeout=15).stdout.strip()
        return out, parse_node_version(out)
    except (OSError, subprocess.SubprocessError):
        return None, None


def isolated_node_binary(home):
    root = Path(home) / '.local/share/context-mode-portable/node'
    return root / ('node.exe' if os.name == 'nt' else 'bin/node')


def context_mode_node_status(home=None):
    sys_raw, sys_tuple = detect_node_version('node')
    sys_ok = bool(sys_tuple and sys_tuple >= CONTEXT_MODE_MIN_NODE)
    iso_bin = isolated_node_binary(home) if home is not None else None
    iso_raw, iso_tuple = detect_node_version(iso_bin) if iso_bin and iso_bin.is_file() else (None, None)
    iso_ok = bool(iso_tuple and iso_tuple >= CONTEXT_MODE_MIN_NODE)
    return {
        'min_node': CONTEXT_MODE_MIN_NODE_STR,
        'system_node': sys_raw,
        'system_meets_min': sys_ok,
        'isolated_node': iso_raw,
        'isolated_meets_min': iso_ok,
        'ready': sys_ok or iso_ok,
        'mode': 'system' if sys_ok else ('isolated' if iso_ok else 'needs-isolated-bootstrap'),
    }

def native_catalog(**kwargs):
    # Bun's CLI can exit before a large piped stdout is flushed on Linux.
    # A regular-file sink preserves the complete native JSON output.
    with tempfile.TemporaryFile(mode='w+', encoding='utf-8') as output:
        command(['opencode', 'debug', 'skill'], stdout=output, **kwargs)
        output.seek(0)
        return json.load(output)

def test_temp_root():
    if os.name == 'nt':
        root = Path(tempfile.gettempdir()) / 'opencode'
        root.mkdir(exist_ok=True)
        return root
    return None

def isolated_env(home):
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(('OPENCODE_', 'ECC_MEMORY_', 'CONTEXT_MODE_', 'CLAUDE_')) or re.search(r'(API_KEY|TOKEN|PASSWORD|SECRET)$', key):
            env.pop(key, None)
    env.update({'HOME': str(home), 'USERPROFILE': str(home), 'CODEX_HOME': str(home / '.codex'),
        'CLAUDE_CONFIG_DIR': str(home / '.claude'),
        'CONTEXT_MODE_DATA_DIR': str(home / '.context-mode'),
        'XDG_CONFIG_HOME': str(home / '.config'),
        'XDG_DATA_HOME': str(home / '.local/share/opencode-portable/data'), 'XDG_CACHE_HOME': str(home / '.cache'),
        'XDG_STATE_HOME': str(home / '.local/state'), 'APPDATA': str(home / 'AppData/Roaming'),
        'LOCALAPPDATA': str(home / 'AppData/Local'), 'OPENCODE_CONFIG_DIR': str(home / '.config/opencode'),
        'OPENCODE_TEST_HOME': str(home), 'PYTHONDONTWRITEBYTECODE': '1', 'IMPECCABLE_NO_UPDATE_CHECK': '1',
        'ECC_MEMORY_HARNESS': 'opencode', **OPENCODE_SPLIT_ENV})
    bin_directory = home / '.local/share/opencode-portable/tools/node_modules/.bin'
    if bin_directory.is_dir():
        env['PATH'] = str(bin_directory) + os.pathsep + env.get('PATH', '')
    return env

def strip_jsonc(text):
    """Remove comments/trailing commas without changing quoted JSON strings."""
    text = text.lstrip('\ufeff')
    pattern = r'("(?:\\.|[^"\\])*")|//[^\r\n]*|/\*[\s\S]*?\*/'
    text = re.sub(pattern, lambda m: m.group(1) or '', text)
    text = re.sub(r'("(?:\\.|[^"\\])*")|,\s*([}\]])', lambda m: m.group(1) or m.group(2), text)
    return json.loads(text)

def structured_asset(data, suffix):
    declared = suffix.lower() in {'.json', '.jsonc'}
    try:
        text = data.decode('utf-8')
        if declared or text.lstrip('\ufeff \t\r\n').startswith(('{', '[')):
            return strip_jsonc(text)
    except (ValueError, UnicodeDecodeError) as error:
        if declared:
            raise ValueError('Invalid declared JSON/JSONC asset') from error
    return None

SENSITIVE_KEY = re.compile(r'(api.?key|token|password|secret|authorization|credential|^auth$)', re.I)

def session_storage(value):
    if isinstance(value, dict):
        if any(k in value for k in ['access_token', 'refresh_token', 'storageState']):
            return True
        if isinstance(value.get('cookies'), list) and any(isinstance(c, dict) and 'value' in c and 'domain' in c for c in value['cookies']):
            return True
        return any(session_storage(v) for v in value.values())
    if isinstance(value, list):
        return any(session_storage(v) for v in value)
    return False

def structured_credentials(value):
    if isinstance(value, dict):
        for key, item in value.items():
            search_metric = key == 'token_coverage' and isinstance(item, (int, float)) and 0 <= item <= 1
            if not search_metric and SENSITIVE_KEY.search(key) and item and not (isinstance(item, str) and item.startswith('{env:')):
                return True
            if structured_credentials(item):
                return True
    elif isinstance(value, list):
        return any(structured_credentials(v) for v in value)
    return False

def sanitized_config(config, secrets=None):
    required = set()
    def walk(value, path=()):
        if isinstance(value, dict):
            output = {}
            for key, item in value.items():
                header = 'headers' in path and key.lower() not in {'accept', 'content-type', 'user-agent', 'originator'}
                environment = 'environment' in path and key not in {'ECC_MEMORY_HARNESS', 'BROWSER', 'NODE_ENV'}
                secret_key = bool(SENSITIVE_KEY.search(key)) or header or environment
                if secret_key and item and not isinstance(item, str):
                    raise ValueError('Ambiguous credential structure requires explicit mapping: ' + '.'.join(path + (key,)))
                if secret_key and isinstance(item, str) and item and not item.startswith('{env:'):
                    name = 'CONTEXT7_API_KEY' if key == 'CONTEXT7_API_KEY' else 'OPENCODE_PORTABLE_' + re.sub('[^A-Z0-9_]', '_', '_'.join(path + (key,)).upper())
                    output[key] = '{env:' + name + '}'
                    required.add(name)
                    if secrets is not None:
                        secrets.append(item)
                else:
                    output[key] = walk(item, path + (key,))
            return output
        if isinstance(value, list):
            if path and path[-1] == 'command':
                shell = value and isinstance(value[0], str) and Path(value[0]).name.lower().removesuffix('.exe') in {'sh', 'bash', 'zsh', 'cmd', 'powershell', 'pwsh'}
                risky = any(isinstance(v, str) and (re.search(r'^--?[^=]*(?:api[-_]?key|token|password|secret|auth|credential)', v, re.I)
                    or re.search(r'authorization\s*:|\bbearer\s+\S+|(?:api[-_]?key|token|password|secret)\s*[:=]', v, re.I)) for v in value)
                if shell or risky:
                    raise ValueError('Credential-bearing MCP command requires an environment mapping')
            return [walk(item, path) for item in value]
        if isinstance(value, str):
            required.update(re.findall(r'\{env:([^}]+)\}', value))
            if re.search(r'https?://[^\s/:]+:[^\s/@]+@|[?&](?:key|token|password|secret|api_key)=', value, re.I):
                raise ValueError('Credential-bearing URL requires an environment mapping')
        return value
    return walk(config), sorted(required)
