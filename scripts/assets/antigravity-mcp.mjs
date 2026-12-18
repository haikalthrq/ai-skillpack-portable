#!/usr/bin/env node
// Workspace-aware stdio MCP launcher for Context Mode v2.2.21 in Google Antigravity.
// Avoids NO_PROJECT when Antigravity spawns global MCP servers outside a project directory,
// and falls back to the isolated Node >= 24.15.0 runtime when the host Node is older.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const MIN_NODE = [24, 15, 0];

function parseVer(v) {
  const m = String(v || '').match(/(\d+)\.(\d+)\.(\d+)/);
  return m ? [Number(m[1]), Number(m[2]), Number(m[3])] : [0, 0, 0];
}

function meetsMin(v) {
  const a = parseVer(v);
  for (let i = 0; i < 3; i++) {
    if (a[i] !== MIN_NODE[i]) return a[i] > MIN_NODE[i];
  }
  return true;
}

function homeDir() {
  return process.env.HOME || process.env.USERPROFILE || os.homedir();
}

function existingDir(candidate) {
  if (typeof candidate !== 'string' || !candidate.trim()) return null;
  try {
    const resolved = path.resolve(candidate);
    if (fs.statSync(resolved).isDirectory()) return resolved;
  } catch {}
  return null;
}

function isSystemOrBundleDir(dir, bundleDir) {
  const norm = (p) => path.resolve(p).toLowerCase();
  const target = norm(dir);
  if (bundleDir && target === norm(bundleDir)) return true;
  if (process.platform === 'win32') {
    const winRoot = norm(process.env.WINDIR || 'C:\\Windows');
    if (target === winRoot || target.startsWith(winRoot + '\\')) return true;
  }
  return false;
}

function resolveWorkspace(argv, home, bundleDir) {
  const flagIdx = argv.indexOf('--workspace-folder');
  if (flagIdx >= 0 && argv[flagIdx + 1]) {
    const explicit = existingDir(argv[flagIdx + 1]);
    if (explicit) return explicit;
  }
  for (const key of ['CONTEXT_MODE_WORKSPACE', 'ANTIGRAVITY_WORKSPACE']) {
    const fromEnv = existingDir(process.env[key]);
    if (fromEnv) return fromEnv;
  }
  const stateFile = path.join(home, '.gemini', 'config', 'state', 'context-mode-workspace.json');
  try {
    const state = JSON.parse(fs.readFileSync(stateFile, 'utf8'));
    const fromState = existingDir(state?.workspaceDir);
    if (fromState && !isSystemOrBundleDir(fromState, bundleDir)) return fromState;
  } catch {}
  const cwd = existingDir(process.cwd());
  if (cwd && !isSystemOrBundleDir(cwd, bundleDir)) return cwd;
  return existingDir(home) || process.cwd();
}

function resolveNode(home) {
  if (meetsMin(process.versions.node)) return process.execPath;
  const rel = process.platform === 'win32' ? 'node.exe' : path.join('bin', 'node');
  const iso = path.join(home, '.local', 'share', 'context-mode-portable', 'node', rel);
  if (fs.existsSync(iso)) return iso;
  console.error(
    `context-mode requires Node >= 24.15.0 (current: v${process.versions.node}). ` +
    `Run "python scripts/bootstrap.py --apply" to install the isolated Node 24.15.0 runtime.`
  );
  process.exit(1);
}

const home = homeDir();
const serverPath =
  process.env.CONTEXT_MODE_SERVER_PATH ||
  path.join(home, '.local', 'share', 'opencode-portable', 'tools', 'node_modules', 'context-mode', 'server.mjs');

if (!fs.existsSync(serverPath)) {
  console.error(`context-mode server.mjs not found at ${serverPath}. Run "python scripts/bootstrap.py --apply".`);
  process.exit(1);
}

const workspaceDir = resolveWorkspace(process.argv.slice(2), home, path.dirname(serverPath));
const nodeBin = resolveNode(home);
const child = spawn(nodeBin, [serverPath, '--agent', 'vscode', '--workspace-folder', workspaceDir], {
  cwd: workspaceDir,
  env: process.env,
  stdio: 'inherit',
  windowsHide: true,
});

for (const sig of ['SIGINT', 'SIGTERM']) {
  process.on(sig, () => {
    try { child.kill(sig); } catch {}
  });
}

child.on('exit', (code, signal) => {
  if (signal) process.kill(process.pid, signal);
  process.exit(code ?? 1);
});
