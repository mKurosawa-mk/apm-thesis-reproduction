"""Exact external sort for catalogs whose minimum circuit weight is at least W/2."""
import argparse
from collections import Counter
from contextlib import ExitStack, closing
import heapq
from itertools import combinations, islice
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time

import apm_kernel_catalog as kernel
from apm_disk_compose import compose_disk


def records(path, size):
    with path.open('rb') as stream:
        while block := stream.read(size * 4096):
            if len(block) % size:
                raise ValueError(f'Truncated sort run: {path}')
            for index in range(0, len(block), size):
                yield block[index:index + size]


def merge(paths, size):
    with ExitStack() as stack:
        streams = [stack.enter_context(closing(records(path, size))) for path in paths]
        yield from heapq.merge(*streams)


def sorted_records(keys, scratch, size, chunk_size, fan_in):
    """Sort fixed-size big-endian keys with a bounded merge fan-in."""
    paths = []
    for index, batch in enumerate(iter(lambda: list(islice(keys, chunk_size)), [])):
        path = scratch / f'chunk-{index}.bin'
        with path.open('wb') as stream:
            stream.writelines(sorted(batch))
        paths.append(path)
    level = 0
    while len(paths) > fan_in:
        next_paths = []
        for index in range(0, len(paths), fan_in):
            group = paths[index:index + fan_in]
            path = scratch / f'merge-{level}-{index}.bin'
            with path.open('wb') as stream, closing(merge(group, size)) as merged:
                stream.writelines(merged)
            for consumed in group:
                consumed.unlink()
            next_paths.append(path)
        paths = next_paths
        level += 1
    yield from merge(paths, size)


def compose_words(circuits, w, n, directory, *, max_words=None, chunk_size=100_000, fan_in=32,
                  require_split=False, stats=None):
    """Yield unique masks in legacy order. circuits is a repeatable iterator factory.

    For verified minimal circuits of weight >= ceil(W/2), a disjoint union
    within W has exactly two components of weight W/2, or is a circuit itself.
    A lighter circuit triggers the legacy general closure unless require_split.
    """
    if not 1 <= w <= 255 or n < 1 or chunk_size < 1 or fan_in < 2 or (max_words is not None and max_words < 0):
        raise ValueError('Invalid split closure limits')
    width = (n + 7) // 8
    floor = (w + 1) // 2
    active = set()
    count = 0
    circuit_records = 0
    disjoint_pairs = 0
    mode = 'split'

    class NeedsGeneralClosure(Exception):
        pass

    def keys():
        nonlocal circuit_records, disjoint_pairs
        for support in circuits():
            weight = len(support)
            if not 1 <= weight <= w or any(not 0 <= col < n for col in support):
                raise ValueError('Invalid circuit support or weight')
            mask = sum(1 << col for col in support)
            if len(set(support)) != weight:
                raise ValueError('Duplicate column in circuit support')
            if weight < floor:
                raise NeedsGeneralClosure
            circuit_records += 1
            if 2 * weight == w:
                active.add(mask)
            # The final flag distinguishes originals from pairs without changing
            # the order of different (weight, mask) keys.
            yield bytes((weight,)) + mask.to_bytes(width, 'big') + b'\0'
        for first, second in combinations(active, 2):
            if first & second == 0:
                disjoint_pairs += 1
                yield bytes((w,)) + (first | second).to_bytes(width, 'big') + b'\1'

    try:
        with TemporaryDirectory(prefix='.apm-split-', dir=directory) as tmp:
            previous = None
            previous_kind = None
            with closing(sorted_records(iter(keys()), Path(tmp), width + 2, chunk_size, fan_in)) as merged:
                for record in merged:
                    key, kind = record[:-1], record[-1]
                    if key == previous:
                        if require_split and kind == 0:
                            raise ValueError('Duplicate rooted circuit')
                        if require_split and previous_kind == 0:
                            raise ValueError('A rooted circuit is a disjoint union of smaller circuits')
                        continue
                    previous = key
                    previous_kind = kind
                    count += 1
                    if max_words and count > max_words:
                        raise MemoryError(f'EXACT_CATALOG_RESOURCE_LIMIT: >{max_words} kernel words (split closure cap)')
                    yield int.from_bytes(key[1:], 'big')
    except NeedsGeneralClosure:
        if require_split:
            raise ValueError(f'Split closure requires minimum circuit weight at least {floor}') from None
        # No sorted output was yielded: all input is read before the first merge.
        mode = 'general_disk'
        with compose_disk(circuits(), w, n, directory, max_words=max_words) as words:
            yield from words
            count = len(words)
    if stats is not None:
        stats.update(mode=mode, kernel_count=count)
        if mode == 'split':
            stats.update(circuit_records=circuit_records, active_circuits=len(active),
                         disjoint_pairs=disjoint_pairs)


def write_catalog(stream, sides):
    histograms = {}
    stream.write('{')
    for side in 'XZ':
        if side == 'Z':
            stream.write(',')
        stream.write(f'"{side}":[')
        hist = Counter()
        with closing(sides[side]()) as words:
            for index, word in enumerate(words):
                if index:
                    stream.write(',')
                hist[word.bit_count()] += 1
                stream.write(json.dumps(list(kernel.solver.bit_positions(word)), separators=(',', ':')))
        stream.write(']')
        histograms[side] = dict(sorted(hist.items()))
    stream.write('}\n')
    return histograms


def export(config, source, out, w, cap, chunk_size, fan_in):
    started = time.perf_counter()
    source = source.resolve()
    out = out.resolve()
    if source == out or source in out.parents or out in source.parents:
        raise ValueError('Use a separate new output directory outside the source catalog')
    model = kernel.solver.parse_model(config)
    cases = kernel.cases_for_model(model)
    n = model['n']
    out.mkdir(parents=True, exist_ok=False)
    stats = {side: {} for side in 'XZ'}
    pending = out / 'catalog.incomplete'
    catalog = out / 'APM_COMPLETE_KERNEL_CATALOG.json'

    def supports(side):
        count = 0
        for root in range(n):
            document = kernel.verify_entry(kernel.rooted_path(source, side, root), side, root, cases[side], w)
            yield from document['supports']
            count += len(document['supports'])
            if (root + 1) % 48 == 0 or root + 1 == n:
                print(f'SPLIT_ROOTS {side} {root + 1}/{n} CIRCUIT_RECORDS={count}', flush=True)

    def words(side):
        return compose_words(lambda: supports(side), w, n, out, max_words=cap, chunk_size=chunk_size,
                             fan_in=fan_in, require_split=True, stats=stats[side])

    try:
        with pending.open('w', encoding='utf8', newline=None) as stream:
            histograms = write_catalog(stream, {side: lambda side=side: words(side) for side in 'XZ'})
        digest = kernel.file_sha(pending)
        os.replace(pending, catalog)
        report = {
            'status': 'SPLIT_EXPORT_CONDITIONAL_ON_ROOT_COMPLETENESS',
            'scope': 'Checks rooted supports and computes exact closure. Does not replay DFS proofs or certify distance.',
            'catalog_sha256': digest, 'max_weight': w, 'max_composed_words': cap,
            'expected_roots_per_side': n, 'source': str(source),
            'case_hashes': {side: cases[side]['hash'] for side in 'XZ'},
            'sides': stats, 'histograms': histograms,
        }
    except MemoryError as exc:
        report = {'status': 'UNDECIDED_RESOURCE_LIMIT', 'reason': str(exc), 'catalog_sha256': None}
    finally:
        pending.unlink(missing_ok=True)
    report.update(config_sha256=kernel.packed_sha(config), exporter_sha256=kernel.file_sha(__file__),
                  elapsed_seconds=time.perf_counter() - started)
    kernel.atomic_json(out / 'SPLIT_CLOSURE_REPORT.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True, type=Path)
    parser.add_argument('--base-kernel', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--max-weight', type=int, default=16)
    parser.add_argument('--max-composed-words', type=int, default=100_000_000)
    parser.add_argument('--chunk-size', type=int, default=100_000)
    parser.add_argument('--fan-in', type=int, default=32)
    args = parser.parse_args()
    config = json.loads(args.input.read_text(encoding='utf-8-sig'))
    result = export(config, args.base_kernel, args.out, args.max_weight,
                    args.max_composed_words, args.chunk_size, args.fan_in)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result['catalog_sha256'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
