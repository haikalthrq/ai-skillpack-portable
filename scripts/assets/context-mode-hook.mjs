// Antigravity lifecycle hook for Context Mode + filesystem-context.
//   session-start: records active workspace path for the workspace-aware Context Mode MCP launcher.
//   pre-tool-use:  selectively guards against unbounded raw reads (>48 KB without line range) and
//                  unbounded single-file shell dumps (>16 KB); allows all small/ranged/normal work.
// Strictly fail-open (exit 0, {} on error) and camelCase protojson compliant.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const MODE = process.argv[2] || '';
const READ_CAP_BYTES = 48 * 1024;
const SHELL_DUMP_CAP_BYTES = 16 * 1024;
const MEDIA_EXTS = new Set(['.png', '.jpg', '.jpeg', '.gif', '.webp', '.pdf', '.mp3', '.mp4', '.wav', '.avi', '.mov']);
const OWN_CONFIG_SEGMENTS = new Set(['.gemini', '.agents', '.claude', '.codex', '.opencode']);

function homeDir() {
  return process.env.HOME || process.env.USERPROFILE || os.homedir();
}

function readStdin() {
  try {
    return JSON.parse(fs.readFileSync(0, 'utf8') || '{}');
  } catch {
    return {};
  }
}

function emit(obj) {
  process.stdout.write(JSON.stringify(obj));
}

function recordWorkspace(input) {
  const candidates = [];
  if (Array.isArray(input.workspacePaths)) {
    for (const p of input.workspacePaths) {
      if (typeof p === 'string' && p.trim()) candidates.push(p);
    }
  }
  if (typeof input.cwd === 'string' && input.cwd.trim()) candidates.push(input.cwd);
  for (const dir of candidates) {
    try {
      const resolved = path.resolve(dir);
      if (!fs.statSync(resolved).isDirectory()) continue;
      const statePath = path.join(homeDir(), '.gemini', 'config', 'state', 'context-mode-workspace.json');
      fs.mkdirSync(path.dirname(statePath), { recursive: true });
      const payload = JSON.stringify({
        workspaceDir: resolved,
        conversationId: typeof input.conversationId === 'string' ? input.conversationId : '',
        updatedAt: new Date().toISOString(),
      }, null, 2) + '\n';
      const tmp = statePath + '.tmp-' + process.pid;
      fs.writeFileSync(tmp, payload, 'utf8');
      fs.renameSync(tmp, statePath);
      return resolved;
    } catch {}
  }
  return null;
}

function isOwnSkillOrRule(filePath) {
  const parts = path.resolve(filePath).split(/[\\/]+/);
  return parts.some((seg) => OWN_CONFIG_SEGMENTS.has(seg.toLowerCase()));
}

function fileSizeIfRegular(filePath) {
  try {
    const st = fs.statSync(filePath);
    return st.isFile() ? st.size : -1;
  } catch {
    return -1;
  }
}

function handleReadFile(args) {
  if (!args || typeof args !== 'object') return {};
  if (args.StartLine !== undefined || args.EndLine !== undefined || args.ByteOffset !== undefined) return {};
  const target = typeof args.Path === 'string' ? args.Path.trim() : '';
  if (!target) return {};
  const ext = path.extname(target).toLowerCase();
  if (MEDIA_EXTS.has(ext) || isOwnSkillOrRule(target)) return {};
  const size = fileSizeIfRegular(target);
  if (size > READ_CAP_BYTES) {
    return {
      decision: 'deny',
      reason:
        `context-mode: File (${size} B) exceeds 48 KB with no StartLine/EndLine range. ` +
        `Use read_file with StartLine/EndLine for a targeted slice, or use context-mode ` +
        `(ctx_execute / ctx_index + ctx_search) or filesystem-context to keep raw data out of context ` +
        `without hiding errors or losing numeric precision.`,
    };
  }
  return {};
}

function extractSimpleDumpPath(cmd) {
  const trimmed = cmd.trim();
  if (!trimmed || /[|;&`<>]/.test(trimmed)) return null;
  if (/(?:-first|-last|-totalcount|-tail|-head|-n\b|-c\b|--lines|--bytes)/i.test(trimmed)) return null;
  const m = trimmed.match(/^(?:cat|type|get-content|gc)\s+(?:-raw\s+)?(?:"([^"]+)"|'([^']+)'|(\S+))$/i);
  if (!m) return null;
  return m[1] || m[2] || m[3] || null;
}

function handleRunCommand(args, cwd) {
  if (!args || typeof args !== 'object') return {};
  const cmd = typeof args.CommandLine === 'string' ? args.CommandLine : '';
  const target = extractSimpleDumpPath(cmd);
  if (!target) return {};
  const resolved = path.isAbsolute(target) ? target : path.resolve(cwd || process.cwd(), target);
  if (isOwnSkillOrRule(resolved)) return {};
  const size = fileSizeIfRegular(resolved);
  if (size > SHELL_DUMP_CAP_BYTES) {
    return {
      decision: 'deny',
      reason:
        `context-mode: Command dumps a ${size} B file (>16 KB) directly into context. ` +
        `Use context-mode ctx_execute (or bounded slicing/filtering) to process it locally and print only the needed findings.`,
    };
  }
  return {};
}

try {
  const input = readStdin();
  const ws = recordWorkspace(input);
  if (MODE === 'session-start') {
    emit({});
  } else if (MODE === 'pre-tool-use') {
    const tool = input.toolCall || {};
    const name = String(tool.name || '').toLowerCase();
    if (name === 'read_file') emit(handleReadFile(tool.args));
    else if (name === 'run_command') emit(handleRunCommand(tool.args, ws || input.cwd));
    else emit({});
  } else {
    emit({});
  }
} catch {
  emit({});
}
process.exit(0);
