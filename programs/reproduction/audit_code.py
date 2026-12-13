"""Check a published code's matrices and witness, optionally rerunning the lower bound."""

import argparse
import csv
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / 'audit/scripts'))
from audit_lib import build_apm, gf2_bits, parse_seed, sha256, validate_matrices


def verify_witness(witness, matrices, n, d):
    side = witness['side']
    opposite = {'X': 'Z', 'Z': 'X'}[side]
    support, separator = witness['support'], witness['separator']
    for indices in (support, separator):
        if len(indices) != len(set(indices)) or any(not 0 <= i < n for i in indices):
            raise ValueError('Invalid witness column index.')
    v, t = gf2_bits(support), gf2_bits(separator)
    if (len(support) != d or (v & t).bit_count() % 2 != 1
            or any((v & gf2_bits(row)).bit_count() % 2 for row in matrices[opposite])
            or any((t & gf2_bits(row)).bit_count() % 2 for row in matrices[side])):
        raise ValueError('The saved support does not prove the claimed upper bound.')


def search_chunk(binary, matrix, d, timeout, job):
    side, start, stop = job
    try:
        process = subprocess.run(
            [str(binary), str(matrix), side, str(d - 2), '0', str(start), str(stop)],
            capture_output=True, text=True, timeout=timeout or None, check=False,
        )
    except subprocess.TimeoutExpired:
        return False
    expected = (
        rf'roots\[{start},{stop}\) T=0 side={side} W={d - 2} '
        r'nodes=(\d+) kernel_sets=\d+ nontrivial=0 min_nontrivial=-1'
    )
    match = re.fullmatch(expected, process.stdout.strip())
    return process.returncode == 0 and match is not None and int(match[1]) >= stop - start


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--P', required=True, type=int)
    parser.add_argument('--out', type=Path, help='New directory required to run the C lower-bound search')
    parser.add_argument('--cc', default='gcc')
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--chunk', type=int, default=64)
    parser.add_argument('--timeout', type=float, default=0, help='Seconds per root interval, 0 is unlimited')
    args = parser.parse_args()
    if min(args.workers, args.chunk) < 1 or args.timeout < 0:
        parser.error('Invalid worker count, chunk size or timeout.')

    with (ROOT / 'data/code_index.csv').open(encoding='utf-8', newline='') as stream:
        code = next((row for row in csv.DictReader(stream) if int(row['P']) == args.P), None)
    if code is None:
        parser.error(f'Unknown published code P={args.P}.')
    n, k, d = (int(code[key]) for key in ('n', 'k', 'd'))
    coefficients = ROOT / code['coefficients']
    if sha256(coefficients) != code['coefficients_sha256']:
        raise ValueError('Coefficient hash mismatch.')
    matrices = build_apm(parse_seed(coefficients))
    geometry = validate_matrices(matrices, n)
    if geometry['k'] != k or any(geometry['hashes'][side] != code[f'H_{side}_sha256'] for side in ('X', 'Z')):
        raise ValueError('Matrix hashes or logical dimension did not match.')
    witness = json.loads((ROOT / code['witness']).read_text(encoding='utf-8'))
    verify_witness(witness, matrices, n, d)
    print(f'P={args.P}: matrix hashes and [[{n},{k}]] checked, valid witness at weight {d}.', flush=True)
    if args.out is None:
        return 0

    out = args.out.resolve()
    if out.exists():
        parser.error('Choose a new output directory for the lower-bound search.')
    out.mkdir(parents=True)
    binary, matrix = out / 'distance_search.exe', out / 'matrices.txt'
    subprocess.run([args.cc, '-O3', '-std=c11', str(HERE / 'distance_search.c'), '-o', str(binary)], check=True)
    with matrix.open('w', encoding='ascii', newline='\n') as stream:
        for side in ('X', 'Z'):
            stream.write(f'{len(matrices[side])} {n} {args.P}\n')
            stream.writelines(' '.join(map(str, row)) + '\n' for row in matrices[side])
    jobs = [(side, start, min(start + args.chunk, n))
            for start in range(0, n, args.chunk) for side in ('X', 'Z')]
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        passed = list(executor.map(lambda job: search_chunk(binary, matrix, d, args.timeout, job), jobs))
    incomplete = [job for job, done in zip(jobs, passed) if not done]
    summary = {'P': args.P, 'n': n, 'k': k, 'witness_weight': d, 'searched_through': d - 2,
               'intervals': len(jobs), 'incomplete_intervals': incomplete,
               'd_exact': None if incomplete else d}
    (out / 'audit.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    print(f'Lower search complete for {sum(passed)}/{len(jobs)} intervals. {out / "audit.json"}')
    return int(bool(incomplete))


if __name__ == '__main__':
    raise SystemExit(main())
