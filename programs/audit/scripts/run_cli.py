#!/usr/bin/env python3
"""Small, independently testable CLI adapter for run.ps1.

The supplied C++ and Python sources in vendor/ are not modified.
This adapter selects the user's completed APM seed/matrices and delegates to
existing audit.py all + verify. It does not claim an exact distance on lower
bound alone.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import math
from pathlib import Path
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from audit_lib import parse_seed, load_matrices


def file_from_user(spec: str) -> Path:
    """Relative paths are anchored at package root, matching run.ps1 cwd."""
    p = Path(spec).expanduser()
    if not p.is_absolute():
        candidates = [ROOT / p, ROOT.parent / 'codes' / p]
        p = next((item for item in candidates if item.is_file()), candidates[-1])
    p = p.resolve()
    if not p.is_file():
        raise ValueError(f'Input file does not exist: {p}')
    return p


def validate_seed_for_P(path: Path, p: int, j: int, l: int) -> None:
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict):
        raise ValueError('Seed JSON must be an object')
    for source in [data, data.get('seed')]:
        if not isinstance(source, dict):
            continue
        for key, expected in [('P', p), ('p', p), ('J', j), ('j', j), ('L', l), ('l', l)]:
            if key in source and source[key] != expected:
                raise ValueError(f'INPUT_PARAMETER_MISMATCH: {path} sets {key}={source[key]!r}, but command requires {expected}')
    # Also checks coefficient shapes and invertible multipliers.
    parse_seed(path, p=p, j=j, l=l)


def validate_matrices_for_P(path: Path, p: int, j: int, l: int) -> None:
    matrices = load_matrices(path)
    for side in 'XZ':
        count = len(matrices[side])
        if count != j * p:
            raise ValueError(f'INPUT_PARAMETER_MISMATCH: matrices {side} has {count} rows, expected J*P={j*p}')
        for idx, row in enumerate(matrices[side]):
            if not isinstance(row, list) or any(not isinstance(c, int) or isinstance(c, bool) or c < 0 or c >= p*l for c in row):
                raise ValueError(f'{side} row {idx} has invalid column index for P*L={p*l}')


def resolve_inputs(a: argparse.Namespace):
    if a.seed and a.matrices:
        seed, matrices = file_from_user(a.seed), file_from_user(a.matrices)
    elif a.seed:
        seed, matrices = file_from_user(a.seed), None
    elif a.matrices:
        seed, matrices = None, file_from_user(a.matrices)
    else:
        seed_file = ROOT / 'inputs' / f'P{a.P}.json'
        matrix_file = ROOT / 'inputs' / f'P{a.P}_matrices.json'
        exists = [p for p in (seed_file, matrix_file) if p.is_file()]
        if len(exists) > 1:
            raise ValueError(f'AMBIGUOUS_INPUT: both {seed_file} and {matrix_file} exist. Use -Seed or -Matrices explicitly.')
        if not exists:
            raise ValueError(
                f'NO_INPUT: place your constructed APM seed in inputs/P{a.P}.json '
                f'(or matrices in inputs/P{a.P}_matrices.json), then rerun; '
                f'alternatively supply -Seed PATH or -Matrices PATH. '
                f'The old teacher example is never silently selected.'
            )
        seed, matrices = (exists[0], None) if exists[0] == seed_file else (None, exists[0])
    if seed is not None:
        validate_seed_for_P(seed, a.P, 3, a.L)
    if matrices is not None:
        validate_matrices_for_P(matrices, a.P, 3, a.L)
    return seed, matrices


def choose_output(spec: str | None, p: int, seed: Path | None = None) -> Path:
    if spec:
        out = Path(spec).expanduser()
        if not out.is_absolute():
            out = ROOT / out
        out = out.resolve()
        if out.exists() and any(out.iterdir()):
            raise ValueError(f'OUTPUT_NOT_EMPTY: {out} (old audit data cannot be overwritten)')
        return out
    token = datetime.now().strftime('%Y%m%d_%H%M%S_%f') + '_' + uuid.uuid4().hex[:6]
    group = seed.stem if seed is not None else f'P{p}_matrices'
    out = ROOT / 'results' / group / token
    if out.exists():
        raise ValueError(f'OUTPUT_COLLISION: {out}')
    return out


def build_command(a: argparse.Namespace, seed: Path | None, matrices: Path | None, out: Path) -> list[str]:
    cmd = [sys.executable, str(ROOT / 'audit.py'), 'all',
           '--out', str(out), '--P', str(a.P), '--J', '3', '--L', str(a.L),
           '--target', str(a.target), '--workers', str(a.workers), '--budget', str(a.budget)]
    if seed is not None:
        cmd += ['--seed', str(seed)]
    if matrices is not None:
        cmd += ['--matrices', str(matrices), '--n', str(a.P * a.L)]
    if a.witnesses:
        cmd += ['--witnesses', str(file_from_user(a.witnesses))]
    if a.exact:
        cmd += ['--exact']
    if a.chunk_roots is not None:
        cmd += ['--chunk-roots', str(a.chunk_roots)]
    if a.compiler:
        cmd += ['--compiler', a.compiler]
    return cmd


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description='Convenience launcher for immutable Kasai C++ APM distance audit')
    p.add_argument('--P', '-P', type=int, help='optional block modulus P; inferred from seed JSON if omitted')
    p.add_argument('--workers', '-workers', type=int, default=8, help='maximum parallel C++ processes')
    p.add_argument('--target', '-target', type=int, default=14, choices=(6, 8, 10, 12, 14, 16))
    p.add_argument('--L', '-L', type=int, default=12)
    p.add_argument('--seed', '-seed', help='seed JSON; default: inputs/P{P}.json')
    p.add_argument('--matrices', '-matrices', help='matrices JSON instead of seed')
    p.add_argument('--witnesses', '-witnesses', help='optional supplied logical witness JSON')
    p.add_argument('--out', '-out', help='new/empty result directory; automatic if omitted')
    p.add_argument('--exact', '-exact', action='store_true', help='search at weight target as well; expensive')
    p.add_argument('--budget', '-budget', type=float, default=600)
    p.add_argument('--chunk-roots', '-chunk-roots', type=int)
    p.add_argument('--compiler', '-compiler', help='C++17 compiler executable (default auto)')
    return p


def main(argv=None) -> int:
    a = parser().parse_args(argv)
    try:
        if a.workers < 1 or a.workers > 64 or a.L < 4 or a.L % 2:
            raise ValueError('workers=1..64, L even >=4 are required')
        if a.P is None:
            if not a.seed:
                raise ValueError('INPUT_REQUIRED: specify --seed JSON with a P field, or supply --P')
            a.P = parse_seed(file_from_user(a.seed))['P']
        if a.P < 2:
            raise ValueError('P must be >= 2')
        if not math.isfinite(a.budget) or a.budget <= 0:
            raise ValueError('Budget must be finite and positive')
        if a.chunk_roots is not None and a.chunk_roots < 1:
            raise ValueError('chunk-roots must be positive')
        seed, matrices = resolve_inputs(a)
        out = choose_output(a.out, a.P, seed)
        cmd = build_command(a, seed, matrices, out)
        print(f'[INPUT] P={a.P} J=3 L={a.L} workers={a.workers} target={a.target} exact={a.exact}', flush=True)
        print('[SEED]', seed if seed else '(matrix-only)', flush=True)
        print('[MATRICES]', matrices if matrices else '(generated from seed)', flush=True)
        print('[OUTPUT]', out, flush=True)
        print('[LOWER_BOUND_ONLY]' if not a.exact and not a.witnesses else '[EXACT_ATTEMPT_OR_WITNESS]', flush=True)
        completed = subprocess.run(cmd, cwd=ROOT, check=False)
        report = out / 'report.json'
        if report.is_file():
            print('[VERIFY] checking recorded root coverage, results, source hashes, and witnesses...', flush=True)
            verified = subprocess.run([sys.executable, str(ROOT/'audit.py'), 'verify', '--out', str(out)], cwd=ROOT, check=False)
            if verified.returncode == 3:
                print('[VERIFY_FAILED] audit artifacts did not validate', file=sys.stderr)
                return 3
            if completed.returncode == 0 and verified.returncode != 0:
                print('[VERIFY_FAILED] inconsistent PASS status', file=sys.stderr)
                return 3
            try:
                final = json.loads(report.read_text(encoding='utf-8'))
                print('[DISTANCE_RESULT]', final.get('status'), 'd_lower_bound=',final.get('d_lower_bound'),
                      'd_exact=',final.get('d_exact'), flush=True)
            except (OSError, ValueError):
                return 3
            print('[REPORT]', out/'REPORT_JA.md', flush=True)
        if completed.returncode:
            return completed.returncode
        return 0
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f'[ERROR] {exc}', file=sys.stderr)
        return 3


if __name__ == '__main__':
    sys.exit(main())
