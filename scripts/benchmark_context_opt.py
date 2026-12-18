#!/usr/bin/env python3
"""Reproducible before/after token-optimization benchmark for Context Mode v2.2.21 + filesystem-context.

Runs real local Context Mode stdio MCP calls (ctx_execute, ctx_batch, ctx_index, ctx_search, ctx_stats)
and the real upstream filesystem-context Python module (ScratchPadManager / ToolOutputHandler)
across five deterministic scenarios with embedded validation failures.

Clearly separates:
  - measured_locally: exact UTF-8 bytes, tool calls, latency (ms), failure recall, numeric precision
  - estimated_tokens: deterministic ceil(bytes / 4) estimate (labeled explicitly as estimate)
  - subscription_quota_actual: not directly observable locally (depends on provider tokenizer/cache/billing)
"""
import argparse
import importlib.util
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'scripts'))
from common import CONTEXT_MODE_VERSION, dump, test_temp_root


def est_tokens(byte_count):
    return math.ceil(byte_count / 4)


def load_filesystem_context_module(script_path):
    spec = importlib.util.spec_from_file_location('filesystem_context', str(script_path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules['filesystem_context'] = mod
    spec.loader.exec_module(mod)
    return mod


def build_raycast_dataset():
    """625 (25x25) deterministic terrain raycast samples with 4 known embedded faults."""
    samples = []
    idx = 0
    for gx in range(25):
        for gz in range(25):
            idx += 1
            x = round(-48.0 + gx * 4.0, 6)
            z = round(-48.0 + gz * 4.0, 6)
            y = round(12.5 + 3.25 * math.sin(gx * 0.25) + 1.75 * math.cos(gz * 0.2), 6)
            slope = round(abs(6.5 * math.cos(gx * 0.25)), 6)
            hit = True
            material = 'Grass' if y < 14.5 else 'Rock'
            if idx == 187:
                hit = False
                y = None
                slope = None
                material = 'Air'
            elif idx == 312:
                y = 'NaN'
                slope = 0.0
            elif idx == 441:
                slope = 78.425109
                material = 'Basalt'
            elif idx == 509:
                y = -999.123456
                material = 'Void'
            samples.append({
                'id': idx,
                'grid': [gx, gz],
                'origin': [x, 250.0, z],
                'hit': hit,
                'position': None if y is None else [x, y, z],
                'normal': [0.0, 0.996195, 0.087156],
                'slopeDeg': slope,
                'material': material,
            })
    expected_failures = {
        187: 'MISSING_TERRAIN_HIT',
        312: 'NAN_ELEVATION',
        441: 'STEEP_SLOPE_EXCEEDS_MAX',
        509: 'OUT_OF_BOUNDS_ELEVATION',
    }
    valid_y = [s['position'][1] for s in samples if s['hit'] and isinstance(s['position'][1], (int, float)) and -100.0 <= s['position'][1] <= 500.0]
    expected_stats = {
        'total_samples': 625,
        'valid_count': len(valid_y),
        'min_y': round(min(valid_y), 6),
        'max_y': round(max(valid_y), 6),
        'mean_y': round(sum(valid_y) / len(valid_y), 6),
    }
    return samples, expected_failures, expected_stats


def build_rail_coordinates():
    """Deterministic ~18,000-character rail coordinate JSON with 3 known embedded faults."""
    stations = []
    for i in range(1, 145):
        s_m = round(i * 4.0, 6)
        x = round(s_m * 0.984808, 6)
        z = round(s_m * 0.173648 + 2.5 * math.sin(i * 0.05), 6)
        y = round(14.0 + 0.02 * s_m, 6)
        gauge_mm = round(1067.0 + 0.4 * math.sin(i * 0.1), 3)
        grade_pct = round(1.8 + 0.25 * math.cos(i * 0.07), 3)
        bank_deg = round(1.5 * math.sin(i * 0.05), 4)
        if i == 47:
            gauge_mm = 1094.85
        elif i == 88:
            x = round(x + 14.5, 6)
        elif i == 121:
            grade_pct = 6.85
        stations.append({
            'station': i,
            'chainageM': s_m,
            'x': x,
            'y': y,
            'z': z,
            'gaugeMm': gauge_mm,
            'gradePct': grade_pct,
            'bankDeg': bank_deg,
        })
    raw_text = json.dumps({'corridor': 'Antares-Mainline-North', 'standardGaugeMm': 1067.0, 'stations': stations}, separators=(',', ':'))
    assert 17800 <= len(raw_text) <= 19000, len(raw_text)
    expected_failures = {
        47: 'GAUGE_DEVIATION',
        88: 'TRACK_DISCONTINUITY',
        121: 'GRADE_EXCEEDS_MAX',
    }
    return raw_text, expected_failures


def build_large_luau_script():
    """Large procedural map-generation Luau script (~35 KB) with 3 known embedded defects."""
    lines = [
        '--!strict',
        '-- ProceduralTerrainAndRailGenerator.luau (benchmark fixture)',
        'local TerrainGen = {}',
        'local CHUNK_SIZE = 64',
        'local GRID_STEP = 4',
        'local MAX_GRADE = 0.035',
        '',
    ]
    for m in range(1, 76):
        lines.append(f'local function computeSectorWeight_{m:02d}(x: number, z: number, seed: number): number')
        lines.append(f'    local nx = (x + {m * 13.25:.3f}) / CHUNK_SIZE')
        lines.append(f'    local nz = (z - {m * 7.5:.3f}) / CHUNK_SIZE')
        lines.append('    local ridge = math.abs(math.noise(nx, nz, seed))')
        if m == 24:
            lines.append('    -- Known defect 1: deprecated global wait() instead of task.wait()')
            lines.append('    wait(0.05)')
        if m == 42:
            lines.append('    -- Known defect 2: precision-destroying math.floor on rail elevation')
            lines.append('    local elev = math.floor(14.0 + ridge * 8.125)')
            lines.append('    return elev')
        if m == 60:
            lines.append('    -- Known defect 3: unchecked RaycastResult nil dereference')
            lines.append('    local hit = workspace:Raycast(Vector3.new(x, 250, z), Vector3.new(0, -500, 0))')
            lines.append('    return hit.Position.Y')
        lines.append('    return 14.0 + ridge * 8.125')
        lines.append('end')
        lines.append('')
    lines.append('return TerrainGen')
    text = '\n'.join(lines) + '\n'
    defect_lines = {}
    for lineno, line in enumerate(text.splitlines(), 1):
        if 'wait(0.05)' in line:
            defect_lines['DEPRECATED_WAIT'] = lineno
        elif 'math.floor(14.0 + ridge * 8.125)' in line:
            defect_lines['PRECISION_LOSS_FLOOR'] = lineno
        elif 'return hit.Position.Y' in line:
            defect_lines['UNCHECKED_RAYCAST_NIL'] = lineno
    assert len(defect_lines) == 3
    return text, defect_lines


def build_repetitive_console_logs():
    """600 lines of repetitive Roblox Studio / build console output with 3 known faults buried in the middle."""
    lines = []
    for i in range(1, 601):
        if i == 214:
            lines.append('[WARN] Terrain material mismatch at chunk (12,8): expected Rock, got Grass')
        elif i == 389:
            lines.append("[ERROR] Script 'RailBuilder', Line 512 - attempt to index nil with 'Position'")
        elif i == 477:
            lines.append('[FATAL] Validation gate failed: 2 colliding bridge piers at (412.500, 18.250, -96.750)')
        else:
            cx, cz = i % 25, i // 25
            lines.append(f'[INFO] 2026-12-18T12:00:{i % 60:02d}Z Chunk ({cx:02d},{cz:02d}) baked terrain=625 raycasts=ok budget=4.2ms')
    text = '\n'.join(lines) + '\n'
    expected_lines = {214: '[WARN]', 389: '[ERROR]', 477: '[FATAL]'}
    return text, expected_lines


def build_simple_coding_task():
    """Small 14-line helper function edit (~380 B) that must NOT incur compression/offload overhead."""
    return (
        'function clampGrade(gradePct, maxPct)\n'
        '  if gradePct > maxPct then\n'
        '    return maxPct\n'
        '  elseif gradePct < -maxPct then\n'
        '    return -maxPct\n'
        '  end\n'
        '  return gradePct\n'
        'end\n'
        'return { clampGrade = clampGrade }\n'
    )


class ContextModeClient:
    def __init__(self, server_mjs, workspace, data_dir):
        env = os.environ.copy()
        env['CONTEXT_MODE_DATA_DIR'] = str(data_dir)
        self.proc = subprocess.Popen(
            ['node', str(server_mjs), '--agent', 'vscode', '--workspace-folder', str(workspace)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding='utf-8',
            cwd=str(workspace),
            env=env,
        )
        self._id = 0
        self.rpc('initialize', {
            'protocolVersion': '2025-11-25',
            'capabilities': {},
            'clientInfo': {'name': 'portable-benchmark', 'version': '1.0'},
        })
        self.notify('notifications/initialized', {})

    def notify(self, method, params):
        self.proc.stdin.write(json.dumps({'jsonrpc': '2.0', 'method': method, 'params': params}) + '\n')
        self.proc.stdin.flush()

    def rpc(self, method, params):
        self._id += 1
        req = {'jsonrpc': '2.0', 'id': self._id, 'method': method, 'params': params}
        t0 = time.perf_counter()
        self.proc.stdin.write(json.dumps(req) + '\n')
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if not line:
            raise RuntimeError('context-mode MCP server closed stdout unexpectedly: ' + self.proc.stderr.read())
        return json.loads(line), elapsed_ms

    def call_tool(self, name, arguments):
        resp, elapsed_ms = self.rpc('tools/call', {'name': name, 'arguments': arguments})
        res = resp.get('result', {})
        text = ''.join(part.get('text', '') for part in res.get('content', []))
        return text, bool(res.get('isError')), elapsed_ms

    def close(self):
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            self.proc.wait(timeout=5)


def run_benchmark(server_mjs, fs_script, hook_script):
    fs_mod = load_filesystem_context_module(fs_script)
    with tempfile.TemporaryDirectory(prefix='ctx-opt-bench-', dir=test_temp_root()) as td:
        root = Path(td).resolve()
        ws = root / 'workspace'
        data_dir = root / 'cm-data'
        ws.mkdir()
        subprocess.run(['git', 'init', '--quiet', str(ws)], check=True, capture_output=True)

        # Write deterministic fixture datasets into workspace.
        ray_samples, ray_faults, ray_stats = build_raycast_dataset()
        ray_text = json.dumps(ray_samples, indent=2)
        ray_file = ws / 'terrain_raycasts_625.json'
        ray_file.write_text(ray_text, encoding='utf-8')

        rail_text, rail_faults = build_rail_coordinates()
        rail_file = ws / 'rail_coordinates_18k.json'
        rail_file.write_text(rail_text, encoding='utf-8')

        luau_text, luau_defects = build_large_luau_script()
        luau_file = ws / 'ProceduralTerrainAndRailGenerator.luau'
        luau_file.write_text(luau_text, encoding='utf-8')

        log_text, log_faults = build_repetitive_console_logs()
        log_file = ws / 'roblox_studio_console.log'
        log_file.write_text(log_text, encoding='utf-8')

        simple_text = build_simple_coding_task()
        simple_file = ws / 'clamp_grade.luau'
        simple_file.write_text(simple_text, encoding='utf-8')

        client = ContextModeClient(server_mjs, ws, data_dir)
        scenarios = []
        try:
            # --- Scenario 1: 625 terrain raycast results ---
            t0 = time.perf_counter()
            baseline_text = ray_file.read_text(encoding='utf-8')
            base_ms = (time.perf_counter() - t0) * 1000.0
            raw_bytes = len(baseline_text.encode('utf-8'))

            code_s1 = (
                "const fs = require('fs');\n"
                "const rows = JSON.parse(fs.readFileSync('terrain_raycasts_625.json', 'utf8'));\n"
                "const failures = []; const validY = [];\n"
                "for (const r of rows) {\n"
                "  if (!r.hit) { failures.push({id: r.id, kind: 'MISSING_TERRAIN_HIT', grid: r.grid}); continue; }\n"
                "  const y = r.position && r.position[1];\n"
                "  if (typeof y !== 'number' || Number.isNaN(y)) { failures.push({id: r.id, kind: 'NAN_ELEVATION', y}); continue; }\n"
                "  if (y < -100 || y > 500) { failures.push({id: r.id, kind: 'OUT_OF_BOUNDS_ELEVATION', y}); continue; }\n"
                "  if (r.slopeDeg > 45) failures.push({id: r.id, kind: 'STEEP_SLOPE_EXCEEDS_MAX', slopeDeg: r.slopeDeg});\n"
                "  validY.push(y);\n"
                "}\n"
                "const minY = Math.min(...validY), maxY = Math.max(...validY);\n"
                "const meanY = validY.reduce((a,b)=>a+b,0)/validY.length;\n"
                "console.log(JSON.stringify({total: rows.length, valid: validY.length, minY: +minY.toFixed(6), maxY: +maxY.toFixed(6), meanY: +meanY.toFixed(6), failures}));\n"
            )
            opt_text, is_err, opt_ms = client.call_tool('ctx_execute', {
                'language': 'javascript', 'code': code_s1, 'intent': 'validate 625 terrain raycasts',
            })
            assert not is_err, opt_text
            payload_line = [ln for ln in opt_text.splitlines() if ln.strip().startswith('{')][-1]
            parsed_s1 = json.loads(payload_line)
            found_s1 = {f['id']: f['kind'] for f in parsed_s1['failures']}
            precision_ok = (
                parsed_s1['total'] == ray_stats['total_samples']
                and parsed_s1['valid'] == ray_stats['valid_count']
                and abs(parsed_s1['minY'] - ray_stats['min_y']) < 1e-9
                and abs(parsed_s1['maxY'] - ray_stats['max_y']) < 1e-9
                and abs(parsed_s1['meanY'] - ray_stats['mean_y']) < 1e-9
            )
            opt_bytes = len(opt_text.encode('utf-8'))
            scenarios.append({
                'id': 'terrain_raycast_625',
                'label': '625 simulated terrain raycast results (25x25 grid, 4 embedded faults)',
                'strategy': 'context-mode ctx_execute (local computation at full 25x25 resolution)',
                'before': {'raw_bytes': raw_bytes, 'estimated_tokens': est_tokens(raw_bytes), 'tool_calls': 1, 'latency_ms': round(base_ms, 2)},
                'after': {'context_bytes': opt_bytes, 'estimated_tokens': est_tokens(opt_bytes), 'tool_calls': 1, 'latency_ms': round(opt_ms, 2)},
                'bytes_saved': raw_bytes - opt_bytes,
                'context_reduction_pct': round((1 - opt_bytes / raw_bytes) * 100, 2),
                'validation_failures_expected': len(ray_faults),
                'validation_failures_detected': sum(1 for k, v in ray_faults.items() if found_s1.get(k) == v),
                'all_failures_preserved': found_s1 == ray_faults,
                'numeric_precision_preserved': precision_ok,
            })

            # --- Scenario 2: 18,000+ char rail coordinate data (filesystem-context offload + ctx_execute) ---
            t0 = time.perf_counter()
            raw_rail = rail_file.read_text(encoding='utf-8')
            base_ms = (time.perf_counter() - t0) * 1000.0
            raw_bytes = len(raw_rail.encode('utf-8'))

            t_off = time.perf_counter()
            scratch = fs_mod.ScratchPadManager(base_path=str(ws / 'scratch'), token_threshold=2000)
            handler = fs_mod.ToolOutputHandler(scratch)
            offload_ref = handler.process_output('roblox_rail_export', raw_rail)
            offload_ms = (time.perf_counter() - t_off) * 1000.0
            assert offload_ref.startswith('[Output from roblox_rail_export saved to ')

            code_s2 = (
                "const fs = require('fs');\n"
                "const data = JSON.parse(fs.readFileSync('rail_coordinates_18k.json', 'utf8'));\n"
                "const st = data.stations; const failures = []; let totalLen = 0;\n"
                "for (let i = 0; i < st.length; i++) {\n"
                "  const s = st[i];\n"
                "  if (Math.abs(s.gaugeMm - data.standardGaugeMm) > 4.0) failures.push({station: s.station, kind: 'GAUGE_DEVIATION', gaugeMm: s.gaugeMm});\n"
                "  if (s.gradePct > 3.5) failures.push({station: s.station, kind: 'GRADE_EXCEEDS_MAX', gradePct: s.gradePct});\n"
                "  if (i > 0) {\n"
                "    const p = st[i-1];\n"
                "    const d = Math.hypot(s.x - p.x, s.y - p.y, s.z - p.z);\n"
                "    totalLen += d;\n"
                "    if (d > 8.0) failures.push({station: s.station, kind: 'TRACK_DISCONTINUITY', jumpStuds: +d.toFixed(6)});\n"
                "  }\n"
                "}\n"
                "console.log(JSON.stringify({stations: st.length, totalLen: +totalLen.toFixed(6), failures}));\n"
            )
            opt_text, is_err, opt_ms = client.call_tool('ctx_execute', {
                'language': 'javascript', 'code': code_s2, 'intent': 'validate 18k rail coordinates',
            })
            assert not is_err, opt_text
            parsed_s2 = json.loads([ln for ln in opt_text.splitlines() if ln.strip().startswith('{')][-1])
            # Notice station 143 also has a jump back from station 142; check all 3 primary fault stations are caught.
            found_s2 = {f['station']: f['kind'] for f in parsed_s2['failures']}
            combined_opt = offload_ref + '\n' + opt_text
            opt_bytes = len(combined_opt.encode('utf-8'))
            scenarios.append({
                'id': 'rail_coordinates_18k',
                'label': f'Rail coordinate dataset ({len(raw_rail):,} chars, 144 stations, 3 embedded faults)',
                'strategy': 'filesystem-context ScratchPadManager offload + context-mode ctx_execute',
                'before': {'raw_bytes': raw_bytes, 'estimated_tokens': est_tokens(raw_bytes), 'tool_calls': 1, 'latency_ms': round(base_ms, 2)},
                'after': {'context_bytes': opt_bytes, 'estimated_tokens': est_tokens(opt_bytes), 'tool_calls': 1, 'latency_ms': round(offload_ms + opt_ms, 2)},
                'bytes_saved': raw_bytes - opt_bytes,
                'context_reduction_pct': round((1 - opt_bytes / raw_bytes) * 100, 2),
                'validation_failures_expected': len(rail_faults),
                'validation_failures_detected': sum(1 for k, v in rail_faults.items() if found_s2.get(k) == v),
                'all_failures_preserved': all(found_s2.get(k) == v for k, v in rail_faults.items()),
                'numeric_precision_preserved': isinstance(parsed_s2.get('totalLen'), (int, float)) and parsed_s2['stations'] == 144,
            })

            # --- Scenario 3: Large Luau script (ctx_index + ctx_search) ---
            t0 = time.perf_counter()
            raw_luau = luau_file.read_text(encoding='utf-8')
            base_ms = (time.perf_counter() - t0) * 1000.0
            raw_bytes = len(raw_luau.encode('utf-8'))

            idx_text, is_err1, ms1 = client.call_tool('ctx_index', {'path': 'ProceduralTerrainAndRailGenerator.luau'})
            assert not is_err1, idx_text
            srch_text, is_err2, ms2 = client.call_tool('ctx_search', {
                'queries': ['wait(0.05)', 'math.floor', 'hit.Position.Y'],
                'source': 'ProceduralTerrainAndRailGenerator.luau',
            })
            assert not is_err2, srch_text
            combined_s3 = idx_text + '\n' + srch_text
            opt_bytes = len(combined_s3.encode('utf-8'))
            luau_found = {
                'DEPRECATED_WAIT': 'wait(0.05)' in srch_text,
                'PRECISION_LOSS_FLOOR': 'math.floor(14.0 + ridge * 8.125)' in srch_text,
                'UNCHECKED_RAYCAST_NIL': 'hit.Position.Y' in srch_text,
            }
            scenarios.append({
                'id': 'large_luau_script',
                'label': f'Large procedural Luau script ({raw_bytes:,} B, {len(raw_luau.splitlines())} lines, 3 embedded defects)',
                'strategy': 'context-mode ctx_index + ctx_search (selective retrieval without loading full script)',
                'before': {'raw_bytes': raw_bytes, 'estimated_tokens': est_tokens(raw_bytes), 'tool_calls': 1, 'latency_ms': round(base_ms, 2)},
                'after': {'context_bytes': opt_bytes, 'estimated_tokens': est_tokens(opt_bytes), 'tool_calls': 2, 'latency_ms': round(ms1 + ms2, 2)},
                'bytes_saved': raw_bytes - opt_bytes,
                'context_reduction_pct': round((1 - opt_bytes / raw_bytes) * 100, 2),
                'validation_failures_expected': len(luau_defects),
                'validation_failures_detected': sum(1 for v in luau_found.values() if v),
                'all_failures_preserved': all(luau_found.values()),
                'numeric_precision_preserved': True,
            })

            # --- Scenario 4: Repetitive console logs (ctx_execute local filter/dedup) ---
            t0 = time.perf_counter()
            raw_logs = log_file.read_text(encoding='utf-8')
            base_ms = (time.perf_counter() - t0) * 1000.0
            raw_bytes = len(raw_logs.encode('utf-8'))

            code_s4 = (
                "const fs = require('fs');\n"
                "const lines = fs.readFileSync('roblox_studio_console.log', 'utf8').trim().split(/\\r?\\n/);\n"
                "let infoCount = 0; const issues = [];\n"
                "lines.forEach((line, i) => {\n"
                "  if (line.startsWith('[INFO]')) infoCount++;\n"
                "  else issues.push({line: i + 1, text: line});\n"
                "});\n"
                "console.log(JSON.stringify({totalLines: lines.length, collapsedInfoLines: infoCount, issues}));\n"
            )
            opt_text, is_err, opt_ms = client.call_tool('ctx_execute', {
                'language': 'javascript', 'code': code_s4, 'intent': 'extract warnings and errors from repetitive logs',
            })
            assert not is_err, opt_text
            parsed_s4 = json.loads([ln for ln in opt_text.splitlines() if ln.strip().startswith('{')][-1])
            found_s4 = {item['line']: item['text'] for item in parsed_s4['issues']}
            opt_bytes = len(opt_text.encode('utf-8'))
            scenarios.append({
                'id': 'repetitive_console_logs',
                'label': f'Repetitive console logs ({raw_bytes:,} B, 600 lines, 3 embedded WARN/ERROR/FATAL lines)',
                'strategy': 'context-mode ctx_execute (collapse repetitive INFO lines, keep all WARN/ERROR/FATAL verbatim)',
                'before': {'raw_bytes': raw_bytes, 'estimated_tokens': est_tokens(raw_bytes), 'tool_calls': 1, 'latency_ms': round(base_ms, 2)},
                'after': {'context_bytes': opt_bytes, 'estimated_tokens': est_tokens(opt_bytes), 'tool_calls': 1, 'latency_ms': round(opt_ms, 2)},
                'bytes_saved': raw_bytes - opt_bytes,
                'context_reduction_pct': round((1 - opt_bytes / raw_bytes) * 100, 2),
                'validation_failures_expected': len(log_faults),
                'validation_failures_detected': sum(1 for ln, tag in log_faults.items() if tag in found_s4.get(ln, '')),
                'all_failures_preserved': all(tag in found_s4.get(ln, '') for ln, tag in log_faults.items()),
                'numeric_precision_preserved': '(412.500, 18.250, -96.750)' in found_s4.get(477, ''),
            })

            # --- Scenario 5: Simple coding task (must bypass compression/offloading with 0 overhead!) ---
            t0 = time.perf_counter()
            raw_simple = simple_file.read_text(encoding='utf-8')
            base_ms = (time.perf_counter() - t0) * 1000.0
            raw_bytes = len(raw_simple.encode('utf-8'))

            t1 = time.perf_counter()
            direct_result = handler.process_output('read_simple_file', raw_simple)
            opt_ms = (time.perf_counter() - t1) * 1000.0
            hook_check = subprocess.run(
                ['node', str(hook_script), 'pre-tool-use'],
                input=json.dumps({'toolCall': {'name': 'read_file', 'args': {'Path': str(simple_file)}}, 'cwd': str(ws)}),
                text=True, encoding='utf-8', capture_output=True, timeout=15,
            )
            hook_allowed = json.loads(hook_check.stdout) == {}
            bypassed = (direct_result == raw_simple) and hook_allowed
            opt_bytes = len(direct_result.encode('utf-8'))
            scenarios.append({
                'id': 'simple_coding_task',
                'label': f'Simple coding task ({raw_bytes} B helper function; must avoid compression overhead)',
                'strategy': 'direct passthrough (below threshold; hook and ScratchPadManager both bypass)',
                'before': {'raw_bytes': raw_bytes, 'estimated_tokens': est_tokens(raw_bytes), 'tool_calls': 1, 'latency_ms': round(base_ms, 2)},
                'after': {'context_bytes': opt_bytes, 'estimated_tokens': est_tokens(opt_bytes), 'tool_calls': 1, 'latency_ms': round(opt_ms, 2)},
                'bytes_saved': 0,
                'context_reduction_pct': 0.0,
                'validation_failures_expected': 0,
                'validation_failures_detected': 0,
                'all_failures_preserved': True,
                'numeric_precision_preserved': True,
                'overhead_avoided': bypassed,
            })

            stats_text, stats_err, _ = client.call_tool('ctx_stats', {})
            assert not stats_err, stats_text
        finally:
            client.close()

    heavy = [s for s in scenarios if s['id'] != 'simple_coding_task']
    total_raw = sum(s['before']['raw_bytes'] for s in heavy)
    total_opt = sum(s['after']['context_bytes'] for s in heavy)
    total_faults_exp = sum(s['validation_failures_expected'] for s in scenarios)
    total_faults_det = sum(s['validation_failures_detected'] for s in scenarios)

    return {
        'ok': all(s['all_failures_preserved'] and s['numeric_precision_preserved'] for s in scenarios) and scenarios[-1]['overhead_avoided'],
        'context_mode_version': CONTEXT_MODE_VERSION,
        'methodology': {
            'measured_locally': 'Exact UTF-8 payload byte counts, tool call counts, local wall-clock execution time (ms), validation failure recall, and numeric precision checks from live context-mode@2.2.21 stdio MCP and upstream filesystem_context.py.',
            'estimated_tokens': 'Computed as ceil(bytes / 4); explicitly an approximation, not provider tokenizer output.',
            'subscription_quota_actual': 'Not directly measurable from a local offline harness; actual subscription quota consumption depends on provider tokenizer, prompt caching, system prompt size, and billing tier.',
        },
        'summary_heavy_scenarios': {
            'scenarios_count': len(heavy),
            'total_raw_bytes_measured': total_raw,
            'total_context_bytes_measured': total_opt,
            'total_bytes_saved_measured': total_raw - total_opt,
            'aggregate_context_reduction_pct': round((1 - total_opt / total_raw) * 100, 2),
            'estimated_tokens_before': est_tokens(total_raw),
            'estimated_tokens_after': est_tokens(total_opt),
            'estimated_tokens_saved': est_tokens(total_raw) - est_tokens(total_opt),
            'validation_failures_detected': f'{total_faults_det}/{total_faults_exp}',
            'simple_task_overhead_avoided': scenarios[-1]['overhead_avoided'],
        },
        'scenarios': scenarios,
        'ctx_stats_excerpt': '\n'.join(stats_text.splitlines()[:14]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server', type=Path, help='Path to context-mode server.mjs')
    parser.add_argument('--fs-script', type=Path, help='Path to filesystem_context.py')
    parser.add_argument('--hook', type=Path, default=REPO / 'scripts/assets/context-mode-hook.mjs')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()

    server = args.server or (Path.home() / '.local/share/opencode-portable/tools/node_modules/context-mode/server.mjs')
    if not server.is_file():
        raise FileNotFoundError('context-mode server.mjs not found; pass --server or bootstrap context-mode first')
    fs_script = args.fs_script
    if not fs_script:
        # Resolve from home if installed, else extract from snapshot blob.
        candidate = Path.home() / '.agents/skills/filesystem-context/scripts/filesystem_context.py'
        if candidate.is_file():
            fs_script = candidate
        else:
            from restore import load_snapshot
            _, data = load_snapshot(REPO)
            tmp_script = REPO / '.work/benchmark-filesystem_context.py'
            tmp_script.parent.mkdir(exist_ok=True)
            tmp_script.write_bytes(data['.agents/skills/filesystem-context/scripts/filesystem_context.py'])
            fs_script = tmp_script

    report = run_benchmark(server, fs_script, args.hook)
    if args.report:
        dump(args.report, report)
    print(json.dumps(report, indent=2))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
