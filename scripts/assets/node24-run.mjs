#!/usr/bin/env node
// Portable Node >= 24.15.0 runner for Context Mode.
// Uses current Node when >= 24.15.0; falls back to isolated portable Node on older hosts.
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

function resolveNode() {
  if (meetsMin(process.versions.node)) return process.execPath;
  const rel = process.platform === 'win32' ? 'node.exe' : path.join('bin', 'node');
  const iso = path.join(homeDir(), '.local', 'share', 'context-mode-portable', 'node', rel);
  if (fs.existsSync(iso)) return iso;
  console.error(
    `context-mode requires Node >= 24.15.0 (current: v${process.versions.node}). ` +
    `Run "python scripts/bootstrap.py --apply" to install the isolated portable Node 24.15.0 runtime at ${iso}.`
  );
  process.exit(1);
}

const [, , targetArg, ...restArgs] = process.argv;
if (!targetArg) {
  console.error('node24-run.mjs: missing target script path');
  process.exit(2);
}

const child = spawn(resolveNode(), [path.resolve(targetArg), ...restArgs], {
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
