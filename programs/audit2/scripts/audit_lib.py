"""External, standard-library-only adapter for the unchanged Kasai distance program.

The verifier deliberately does not import the teacher's Python scripts. All physical
column/root indices are zero-based. This is a *fixed-matrix* audit, not a constructor.
"""
from __future__ import annotations
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

ORIGINAL = Path(__file__).resolve().parents[1] / 'vendor' / 'kurosawa_p192_distance_20260918'
PINNED_TEACHER_CORE_SHA256 = {
    'colored_exact.cpp': 'c1c01dffa1ffd1ce486de3a04f7c8c72c6763d31874f4aae0d99b58093041790',
    'patterns_girth6.cpp': 'bffe5d5329654a6e5e5ac19ee17a1ee8e54f3308beca47e083297a88cb3a6a1c',
    'patterns_girth6.txt': '6d11c495348f8582450fc69b5d1c196bc1bd3c5e7d44ee16c19fb8fcbc49e297',
}
CORE_FILES = ('colored_exact.cpp', 'patterns_girth6.cpp', 'patterns_girth6.txt',
              'common.py', 'prepare.py', 'verify.py', 'test_small.py')


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def verify_vendor():
    expected = json.loads((ORIGINAL / 'MANIFEST_SHA256.json').read_text(encoding='utf-8'))
    missing = [name for name, val in expected.items() if not (ORIGINAL / name).is_file()]
    mismatches = [name for name, val in expected.items() if (ORIGINAL / name).is_file() and sha256(ORIGINAL / name) != val]
    for name, pinned_hash in PINNED_TEACHER_CORE_SHA256.items():
        if expected.get(name) != pinned_hash:
            raise ValueError('PINNED_TEACHER_CORE_HASH_MISMATCH '+name)
    if missing or mismatches:
        raise ValueError(f'ORIGINAL_TAMPERED missing={missing} sha256_mismatch={mismatches}')
    return {f: expected[f] for f in CORE_FILES}


def int_list(v, name):
    if not isinstance(v, list) or not all(type(x) is int for x in v):
        raise ValueError(f'{name} must be an integer array')
    return v


def parse_seed(path, p=None, j=None, l=None):
    data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if isinstance(data, dict) and 'seed' in data and isinstance(data['seed'], dict):
        data = {**data, **data['seed']}
    if not isinstance(data, dict):
        raise ValueError('seed must be JSON object with P,J,L,a,b,c,d')
    P = p if p is not None else data.get('P', data.get('p'))
    J = j if j is not None else data.get('J', data.get('j', 3))
    L = l if l is not None else data.get('L', data.get('l', 12))
    if not all(type(x) is int for x in (P, J, L)):
        raise ValueError('P,J,L must be integers (set P in seed or --P)')
    if P < 2 or J != 3 or L < 4 or L % 2:
        raise ValueError('only J=3 and even L>=4 with P>=2 supported by this adapter')
    h = L // 2
    out = {'P': P, 'J': J, 'L': L}
    for key in 'abcd':
        vals = int_list(data.get(key), key)
        if len(vals) != h:
            raise ValueError(f'{key} length {len(vals)} != L/2={h}')
        if key in 'ac' and any(math.gcd(v, P) != 1 for v in vals):
            raise ValueError(f'{key}: multipliers must be units mod P')
        out[key] = [x % P for x in vals]
    return out


def build_apm(seed):
    """Independent literal implementation of the row/block convention in REPORT_JA.md."""
    P, J, L = seed['P'], seed['J'], seed['L']
    half = L // 2
    F = list(zip(seed['a'], seed['b']))
    G = list(zip(seed['c'], seed['d']))
    def inverses(fs):
        return [(pow(u, -1, P), -pow(u, -1, P) * v % P) for u, v in fs]
    Fi, Gi = inverses(F), inverses(G)
    rows = {'X': [], 'Z': []}
    for j in range(J):
        for x in range(P):
            rx, rz = [], []
            for k in range(half):
                for t, xf, zf in [(0, F, Gi), (1, G, Fi)]:
                    u, v = xf[(k-j) % half]
                    rx.append((t*half+k)*P + (u*x+v) % P)
                    u, v = zf[(j-k) % half]
                    rz.append((t*half+k)*P + (u*x+v) % P)
            rows['X'].append(sorted(rx))
            rows['Z'].append(sorted(rz))
    return rows


def load_matrices(path):
    obj = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if isinstance(obj, dict) and 'matrices' in obj:
        obj = obj['matrices']
    if not isinstance(obj, dict):
        raise ValueError('matrix JSON must be an object with X and Z row-support arrays')
    X = obj.get('X', obj.get('HX'))
    Z = obj.get('Z', obj.get('HZ'))
    if not isinstance(X, list) or not isinstance(Z, list):
        raise ValueError('matrix JSON requires X/Z or HX/HZ')
    return {'X': X, 'Z': Z}


def gf2_bits(support):
    v = 0
    for c in support:
        v ^= 1 << c
    return v


def row_basis(rows):
    piv = {}
    for row in rows:
        v = gf2_bits(row)
        while v:
            p = v.bit_length()-1
            if p in piv:
                v ^= piv[p]
            else:
                piv[p] = v
                break
    return piv


def gf2_reduce(v, piv):
    while v:
        p = v.bit_length()-1
        if p not in piv:
            return v
        v ^= piv[p]
    return 0


def sha_rows(rows):
    # Exactly the original teacher's canonical JSON serialization (ASCII integer arrays).
    return hashlib.sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest()


def validate_matrices(matrices, expected_n=None):
    if not isinstance(matrices, dict) or set(matrices) != {'X','Z'}:
        raise ValueError('Expected exactly two matrices: X and Z')
    max_idx = max((v for rr in matrices.values() for r in rr for v in r), default=-1)
    n = expected_n if expected_n is not None else max_idx + 1
    if not isinstance(n, int) or n < 4:
        raise ValueError('invalid matrix width')
    check_columns = {}
    ranks = {}
    row_int = {}
    shape = {}
    for side in 'XZ':
        rows = matrices[side]
        if not isinstance(rows, list) or len(rows) % 3 != 0 or len(rows) < 3:
            raise ValueError(f'{side}: rows count must be positive and divisible by three')
        m = len(rows)
        R = m // 3
        cols = [[] for _ in range(n)]
        for i, r in enumerate(rows):
            if not isinstance(r, list) or not all(type(x) is int for x in r):
                raise ValueError(f'{side}: malformed row {i}')
            if not all(0 <= x < n for x in r):
                raise ValueError(f'{side}: column index out of range in row {i}')
            if len(r) != len(set(r)):
                raise ValueError(f'{side}: duplicate column in row {i}')
            for c in r:
                cols[c].append(i)
        if any(len(c) != 3 for c in cols):
            raise ValueError(f'{side}: every column must have weight exactly three')
        if any([a//R for a in c] != [0,1,2] for c in cols):
            raise ValueError(f'{side}: columns need one check in each ordered row group')
        # A pair of columns in >=2 common check rows constitutes a 4-cycle.
        used = {}
        for col, (a,b,c) in enumerate(cols):
            for pair in ((a,b), (a,c), (b,c)):
                if pair in used:
                    raise ValueError(f'{side}: 4-cycle at columns {used[pair]},{col}')
                used[pair] = col
        piv = row_basis(rows)
        ranks[side] = len(piv)
        row_int[side] = [gf2_bits(r) for r in rows]
        check_columns[side] = cols
        shape[side] = {'rows':m,'cols':n,'rank':ranks[side],
                       'row_weight_min':min(map(len, rows)),
                       'row_weight_max':max(map(len, rows))}
    # test each X row with all Z checks via column adjacency, no dense product
    cols_z = check_columns['Z']
    for r, row in enumerate(matrices['X']):
        parity = set()
        for v in row:
            for z in cols_z[v]:
                if z in parity:
                    parity.remove(z)
                else:
                    parity.add(z)
        if parity:
            raise ValueError(f'CSS_HX_HZT_NONZERO row_X={r} row_Z={min(parity)}')
    return {'n':n, 'm':shape['X']['rows'], 'k':n-ranks['X']-ranks['Z'],
            'ranks':ranks, 'shape':shape, 'hashes':{s:sha_rows(matrices[s]) for s in 'XZ'},
            'css_orthogonal':True, 'column_weight':3, 'girth_at_least_six':True,
            'all_column_groups':3}


def write_engine_inputs(out_dir, matrices, n):
    """Use all n roots, never the 576 representatives from the teacher's example."""
    out_dir = Path(out_dir)
    for side in 'XZ':
        dest = out_dir / side
        dest.mkdir(parents=True, exist_ok=True)
        opp = 'Z' if side == 'X' else 'X'
        checks = matrices[opp]
        cols = [[] for _ in range(n)]
        for i, row in enumerate(checks):
            for v in row:
                cols[v].append(i)
        src = dest / 'allroots.txt'
        with src.open('w', encoding='utf-8', newline='\n') as f:
            f.write(f'{n} {len(checks)} {n}\n')
            f.write(' '.join(map(str, range(n)))+'\n')
            for row in checks:
                f.write(str(len(row))+' '+' '.join(map(str, row))+'\n')
            for c in cols:
                f.write(' '.join(map(str, c))+'\n')
        filt = dest / 'filter.txt'
        with filt.open('w', encoding='utf-8', newline='\n') as f:
            f.write(f'{n} {len(matrices[side])} 0\n')
            for row in matrices[side]:
                f.write(str(len(row))+' '+' '.join(map(str, row))+'\n')


def pattern_inventory(path, max_w=14):
    lines = Path(path).read_text().splitlines()
    if not lines:
        raise ValueError('empty pattern catalog')
    declared = int(lines[0].strip())
    if declared != len(lines)-1:
        raise ValueError(f'pattern catalog count {declared} vs {len(lines)-1}')
    counts = Counter()
    previous = 0
    for line in lines[1:]:
        nums = list(map(int, line.split()))
        w = nums[0]
        if w % 2 or w < 4 or len(nums) != 3*w+1 or w < previous:
            raise ValueError('bad pattern catalog entry/order')
        if any(not 0 <= x < w for x in nums[1:]):
            raise ValueError('bad pattern vertex')
        counts[w] += 1
        previous = w
    for w in range(4, max_w+1, 2):
        if counts[w] < 1:
            raise ValueError(f'catalog missing weight {w}')
    return dict(sorted(counts.items()))


def independent_witness(support, side, matrices, n):
    if not isinstance(support, list) or not all(type(x) is int for x in support) or len(support) != len(set(support)) or not all(0 <= x < n for x in support):
        raise ValueError('bad witness support')
    if not support:
        raise ValueError('empty witness')
    opp = 'Z' if side=='X' else 'X'
    v = gf2_bits(support)
    if any((r & v).bit_count() & 1 for r in map(gf2_bits,matrices[opp])):
        raise ValueError(f'{side}: witness has nonzero opposite syndrome')
    piv = row_basis(matrices[side])
    rem = gf2_reduce(v, piv)
    if not rem:
        raise ValueError(f'{side}: witness is a stabilizer')
    sep = odd_overlap_separator(matrices[side], v)
    t = gf2_bits(sep)
    if any((gf2_bits(r)&t).bit_count() & 1 for r in matrices[side]):
        raise AssertionError('separator has nonzero syndrome')
    if (v&t).bit_count()%2 != 1:
        raise AssertionError('separator has even overlap')
    return {'weight': len(support), 'support_zero_based': sorted(support),
            'stabilizer_rank':len(piv),'rank_with_witness':len(piv)+1,
            'syndrome_weight':0, 'opposite_kernel_separator':sep,
            'overlap_mod2':1}


def odd_overlap_separator(stabs, v):
    """Solve stabs*t=0 and v*t=1 over GF(2) using row elimination with RHS."""
    piv = {}
    for row, rhs in [(gf2_bits(r),0) for r in stabs]+[(v,1)]:
        while row:
            p = row.bit_length()-1
            if p in piv:
                w, h = piv[p]
                row ^= w
                rhs ^= h
            else:
                piv[p] = (row, rhs)
                break
        else:
            if rhs:
                raise ValueError('no odd-overlap separator: stabilizer membership')
    solution = 0
    for p, (row, rhs) in sorted(piv.items()):
        if (((row & solution).bit_count() & 1) ^ rhs):
            solution |= 1 << p
    out=[]
    while solution:
        lowest=solution & -solution
        out.append(lowest.bit_length()-1)
        solution ^= lowest
    return out


def inspect_results(path, log_path, exit_code, inventory, max_weight, matrices, side, n):
    """Never infer PASS solely from exit code or truncated process output."""
    path, log_path = Path(path), Path(log_path)
    if not path.is_file() or not log_path.is_file():
        raise ValueError(f'{side}: missing run log or jsonl')
    log = log_path.read_text(encoding='utf-8', errors='replace')
    rec = [json.loads(t) for t in path.read_text(encoding='utf-8').splitlines() if t.strip()]
    wanted = list(range(4, max_weight+1, 2))
    complete = []
    witness = None
    terminated = False
    for r in rec:
        w = r.get('weight')
        if type(w) is not int or w not in wanted or terminated:
            raise ValueError(f'{side}: malformed/extra weight record')
        if r.get('found') is False:
            if w != wanted[len(complete)]:
                raise ValueError(f'{side}: missing/out-of-order completed weight')
            count = r.get('patterns_completed')
            if count != inventory[w]:
                raise ValueError(f'{side}: incomplete w={w} {count}/{inventory[w]}')
            if not re.search(r'(?m)^COMPLETED w='+str(w)+r' patterns='+str(count)+r'\b', log):
                raise ValueError(f'{side}: completion not mirrored in log')
            complete.append(w)
        elif r.get('found') is True:
            if w != wanted[len(complete)]:
                raise ValueError(f'{side}: missing completed lower weights')
            support = r.get('support')
            if not isinstance(support, list) or len(support) != w:
                raise ValueError(f'{side}: malformed support at w={w}')
            if not re.search(r'(?m)^FOUND NONTRIVIAL w='+str(w)+r'\b', log):
                raise ValueError(f'{side}: witness not mirrored in log')
            witness = independent_witness(support,side,matrices,n)
            terminated = True
        else:
            raise ValueError(f'{side}: no found boolean')
    # A zero exit code and complete record are both necessary for an exhaustive claim.
    normal = exit_code == 0 and ('TIMEOUT' not in log) and ('TOTAL_SECONDS' in log or witness is not None)
    complete_through = complete[-1] if complete else 2
    certified_lower_bound = complete_through+2 if normal else None
    if witness is not None:
        if normal:
            certified_lower_bound = witness['weight']
        else:
            witness = None
    if normal and witness is None and (not complete or complete[-1] != max_weight):
        raise ValueError(f'{side}: process returned success but exhausted record is incomplete')
    return {'complete_weights':complete, 'complete_through':complete_through,
            'certified_lower_bound':certified_lower_bound,
            'witness':witness,'exit_code':exit_code,
            'status':('FOUND_VALID_WITNESS' if witness else 'PASS_FULL_SEARCH') if normal else 'INCOMPLETE',
            'root_count':n,'max_search_weight':max_weight,
            'records_sha256':sha256(path),'log_sha256':sha256(log_path)}


def inventory_paths(out_dir):
    out_dir = Path(out_dir)
    d = {}
    for f in sorted(out_dir.rglob('*')):
        if f.is_file() and f.name != 'MANIFEST_RUN_SHA256.json':
            d[str(f.relative_to(out_dir)).replace('\\','/')] = sha256(f)
    return d
