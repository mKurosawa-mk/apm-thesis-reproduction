"""Independently prove finite-family NO_GO from saved witness supports."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import lru_cache
import argparse
import hashlib
import json
from math import gcd
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / 'apm' / 'even'))
from verify_partial_doubled import sheets, verify as verify_doubled



def require(ok, message):
    if not ok:
        raise ValueError(message)


def bits(value):
    while value:
        low = value & -value
        yield low.bit_length() - 1
        value ^= low


def xor_at(items, selection):
    value = 0
    for j in bits(selection):
        value ^= items[j]
    return value


def add_equation(space, mask, rhs):
    if space is None:
        return None
    for pivot, row, value in space:
        if mask & (1 << pivot):
            mask ^= row
            rhs ^= value
    if not mask:
        return None if rhs else space
    pivot = mask.bit_length() - 1
    return tuple(sorted(((pivot, mask, rhs), *space), reverse=True))


def merge(space, constraints):
    for _, mask, rhs in constraints:
        space = add_equation(space, mask, rhs)
        if space is None:
            break
    return space


def normalize(vectors):
    """Equations for vectors[0] + sum(x_i*vectors[i+1]) = 0."""
    rows = {}
    for i, vector in enumerate(vectors):
        for j in bits(vector):
            rows[j] = rows.get(j, 0) | (1 << i)
    space = ()
    for row in rows.values():
        space = add_equation(space, row >> 1, row & 1)
        if space is None:
            break
    return space


def partition(space, locus):
    """Return disjoint space-minus-locus pieces and the intersection."""
    outside = []
    if locus is None:
        return [space], None
    for _, mask, rhs in locus:
        excluded = add_equation(space, mask, rhs ^ 1)
        if excluded is not None:
            outside.append(excluded)
        space = add_equation(space, mask, rhs)
        if space is None:
            break
    return outside, space


def vector_basis(vectors):
    basis, kernel = {}, []
    for index, value in vectors:
        coefficients, remainder = reduce_vector(value, basis)
        coefficients ^= 1 << index
        if remainder:
            basis[remainder.bit_length() - 1] = (remainder, coefficients)
        else:
            kernel.append(coefficients)
    return basis, kernel


def reduce_vector(value, basis):
    coefficients = 0
    for pivot in sorted(basis, reverse=True):
        if value & (1 << pivot):
            row, source = basis[pivot]
            value ^= row
            coefficients ^= source
    return coefficients, value


def columns(rows, count):
    output = [0] * count
    for i, row in enumerate(rows):
        for j in bits(row):
            output[j] |= 1 << i
    return output


def row_product(left, right_columns):
    width = 3 * (len(right_columns) // 12)
    return sum(xor_at(right_columns, row) << (i * width) for i, row in enumerate(left))


class PhysicalFamily:
    """Half-sheet matrices evaluated at the input and each physical unit toggle."""

    def __init__(self, data):
        P = data['P']
        family = data['modification_family']
        require((data['J'], data['L']) == (3, 12) and type(P) is int and P >= 4 and P % 2 == 0,
                'unsupported geometry')
        require(family == ('translation_half' if P % 4 else 'full_half'), 'unsupported direction family')
        seed = data['seed']
        require(set(seed) == set('abcd') and all(len(seed[k]) == 6 and
                all(type(x) is int and 0 <= x < P for x in seed[k]) for k in seed), 'invalid seed')
        require(all(gcd(x, P) == 1 for k in 'ac' for x in seed[k]), 'nonunit slope')
        self.n = 6 * P
        variants = [seed]
        for k in ('bd' if family == 'translation_half' else 'abcd'):
            for i in range(6):
                variant = {k: list(v) for k, v in seed.items()}
                variant[k][i] = (variant[k][i] + P // 2) % P
                variants.append(variant)
        self.dimension = len(variants) - 1
        self.B, self.T, self.Bcols, self.Tcols = {}, {}, {}, {}
        self.row_basis, self.dependencies = {}, {}
        for side in 'XZ':
            base, lift = sheets(seed, P, side)
            self.B[side] = base
            twists = [lift]
            for variant in variants[1:]:
                projection, twist = sheets(variant, P, side)
                require(projection == base, 'unit toggle changes projection')
                twists.append([a ^ b for a, b in zip(lift, twist)])
            self.T[side] = twists
            self.Bcols[side] = columns(base, self.n)
            self.Tcols[side] = [columns(rows, self.n) for rows in twists]
            self.row_basis[side], self.dependencies[side] = vector_basis(enumerate(base))

        # The two copies of every edge differ only in their sheet bit. With
        # translation toggles this bit is affine directly. For slope toggles
        # h*h=0 mod P and inverse(a+h)=inverse(a)-h*inverse(a)^2. Consequently
        # the CSS product has no quadratic term (the two twist products cancel).
        if row_product(self.B['X'], self.Bcols['Z']):
            self.domain = None
            return
        css_values = [row_product(self.B['X'], tz) ^ row_product(tx, self.Bcols['Z'])
                      for tx, tz in zip(self.T['X'], self.Tcols['Z'])]
        self.domain = normalize(css_values)
        h = P // 2
        for i in range(6):
            for j in range(6):
                if (i + j) % 6 == 3:
                    continue
                values = [((g['a'][i] - 1)*g['d'][j] - (g['c'][j] - 1)*g['b'][i]) % P
                          for g in variants]
                # Quadratic terms vanish since either h*h=0 mod P or slopes are fixed.
                if values[0] % h:
                    self.domain = None
                    return
                require(all(v % h == 0 for v in values), 'A30 projection changed')
                mask = sum(1 << t for t, v in enumerate(values[1:]) if v != values[0])
                self.domain = add_equation(self.domain, mask, values[0] // h)

    @lru_cache(maxsize=96)
    def projected(self, side, p):
        opposite = 'Z' if side == 'X' else 'X'
        require(xor_at(self.Bcols[opposite], p) == 0, 'support is not a projected kernel word')
        local, local_kernel = vector_basis((j, self.Bcols[opposite][j]) for j in bits(p))
        row_rep, remainder = reduce_vector(p, self.row_basis[side])
        twists = [xor_at(cols, p) for cols in self.Tcols[opposite]]
        return opposite, local, local_kernel, row_rep, remainder, twists

    @lru_cache(maxsize=32)
    def lifts(self, side, p, row_rep):
        # Enumerate row representations of p. A folded stabilizer with row
        # index parity r has upper half T^T r plus any projected row.
        reps = [row_rep]
        require(len(self.dependencies[side]) <= 16, 'row dependency enumeration limit')
        for dependency in self.dependencies[side]:
            reps.extend(r ^ dependency for r in tuple(reps))
        return [tuple(xor_at(rows, r) for rows in self.T[side]) for r in reps]

    def condition(self, record, threshold):
        side = record['side']
        require(side in 'XZ' and len(side) == 1, 'invalid side')
        mode = record['type']
        if mode == 'doubled':
            support = int(record['a'], 0)
            require(0 < support < 1 << self.n and 2*support.bit_count() <= threshold,
                    'invalid doubled support')
            opposite = 'Z' if side == 'X' else 'X'
            require(xor_at(self.Bcols[opposite], support) == 0, 'doubled syndrome not zero')
            return (), self.stabilizer_loci(side, 0, 0, [support] + [0]*self.dimension)
        require(mode in ('projected_nonrow', 'row_quotient'), 'unknown witness form')
        p, R = int(record['p'], 0), int(record['R'], 0)
        require(0 < p < 1 << self.n and 0 <= R < 1 << self.n and not p & R
                and p.bit_count() + 2*R.bit_count() <= threshold, 'invalid projected support')
        opposite, local, kernel, row_rep, remainder, twists = self.projected(side, p)
        syndrome = [twists[0] ^ xor_at(self.Bcols[opposite], R), *twists[1:]]
        eta, residual = zip(*(reduce_vector(v, local) for v in syndrome))
        locus = normalize(residual)
        if mode == 'projected_nonrow':
            require(remainder != 0, 'claimed nonrow projection is a row')
            return locus, []
        require(remainder == 0, 'claimed row projection is outside row space')
        # All solutions have upper half R+eta+q. Testing 0 and a basis of
        # the local kernel suffices because the stabilizers form a subspace.
        return locus, [
            self.stabilizer_loci(side, p, row_rep, [eta[0] ^ R ^ q, *eta[1:]])
            for q in (0, *kernel)
        ]

    def stabilizer_loci(self, side, p, row_rep, upper):
        loci = set()
        for lifted in self.lifts(side, p, row_rep):
            offsets = [reduce_vector(a ^ b, self.row_basis[side])[1] for a,b in zip(upper,lifted)]
            locus = normalize(offsets)
            if locus is not None:
                loci.add(locus)
        return sorted(loci)


def restrict(pieces, locus, good):
    if locus is None:
        return pieces
    output = set()
    for piece in pieces:
        outside, hit = partition(piece, locus)
        output.update(outside)
        if hit is not None:
            for allowed in good:
                overlap = merge(hit, allowed)
                if overlap is not None:
                    output.add(overlap)
    return sorted(output)


def audit_record(task):
    try:
        return audit_case(task)
    finally:
        PhysicalFamily.projected.cache_clear()
        PhysicalFamily.lifts.cache_clear()

def audit_case(task):
    started = perf_counter()
    case = Path(task['case'])
    prepared = Path(task['input'])
    reference = prepared.read_bytes()
    require(hashlib.sha256(reference).hexdigest() == task['input_sha256'], 'fixed input hash differs')
    data = json.loads(reference.decode('utf-8-sig'))
    require(data == load(case/'input_normalized.json'), 'case normalized input differs')
    require((data['P'], data['target_distance'], data['modification_family'], data['id'])
            == (task['P'], task['target'], task['family'], task['id']), 'wrong study scope')
    summary = {'P':task['P'],'target':task['target'],'id':task['id'],'family':task['family'],
               'input_sha256':task['input_sha256']}
    certificate = case/'partial_doubled_certificate.json'
    if certificate.is_file():
        evidence = certificate.read_bytes()
        result = verify_doubled(data, json.loads(evidence.decode('utf-8-sig')))
        return dict(summary, method='physical_universal_doubled', **result,
                    evidence_sha256=hashlib.sha256(evidence).hexdigest(), elapsed_seconds=perf_counter()-started)
    model = PhysicalFamily(data)
    remaining = [] if model.domain is None else [model.domain]
    used = Counter()
    evidence = (case/'derived_conditions.jsonl').read_bytes()
    seen_row_supports = set()
    for line in evidence.splitlines():
        if not remaining:
            break
        condition = json.loads(line)
        mode = condition['type']
        if mode == 'row_quotient':
            key = condition['side'], condition['p'], condition['R']
            if key in seen_row_supports:
                continue
            seen_row_supports.add(key)
        locus, good = model.condition(condition, task['target']-2)
        if mode == 'row_quotient':
            for stabilizers in good:
                remaining = restrict(remaining, locus, stabilizers)
        else:
            remaining = restrict(remaining, locus, good)
        used[mode] += 1
    return dict(summary, method='independent_physical_support_coverage',
                status='PASS_INDEPENDENT_NO_GO' if not remaining else 'UNVERIFIED_COVERAGE_REMAINS',
                domain_dimension=None if model.domain is None else model.dimension - len(model.domain),
                remaining_affine_pieces=len(remaining), witnesses_checked=dict(used),
                evidence_sha256=hashlib.sha256(evidence).hexdigest(), elapsed_seconds=perf_counter()-started)


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trial', metavar='Pnnn_Dnn')
    parser.add_argument('--seed')
    parser.add_argument('--workers', type=int, default=2)
    parser.add_argument('--out', type=Path, required=True, help='New directory for audit reports')
    args = parser.parse_args()
    if args.workers < 1 or (args.seed and not args.trial) or args.out.exists():
        parser.error('Use a positive worker count and a new output directory.')

    config = load(ROOT / 'data/trial_config.json')
    if args.trial and args.trial not in config:
        parser.error(f'Unknown trial {args.trial}.')
    selected = [config[args.trial]] if args.trial else config.values()
    tasks = []
    for cohort in selected:
        for record in cohort['cases']:
            if args.seed and record['id'] != args.seed:
                continue
            input_path = ROOT / record['input']
            report = load(ROOT / record['report'])
            tasks.append(dict(P=report['P'], target=report['target'], family=report['family'],
                              id=record['id'], input=str(input_path),
                              input_sha256=report['input_sha256'], case=str(input_path.parent)))
    if not tasks:
        parser.error('No matching seed.')
    args.out.mkdir(parents=True)
    counts = Counter()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        pending = {pool.submit(audit_record, task): task for task in tasks}
        for future in as_completed(pending):
            task = pending[future]
            try:
                result = future.result()
            except Exception as error:
                result = {key: task[key] for key in ('id', 'target', 'P', 'family')}
                result.update(status='ERROR', error=f'{type(error).__name__}: {error}')
            counts[result['status']] += 1
            path = args.out / f"{task['id']}_D{task['target']}.json"
            path.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
            print(task['id'], task['target'], result['status'], flush=True)
    passed = sum(count for status, count in counts.items() if status.startswith('PASS_'))
    summary = dict(total=len(tasks), passed=passed, by_status=dict(counts))
    (args.out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary))
    return int(passed != len(tasks))


if __name__ == '__main__':
    raise SystemExit(main())
