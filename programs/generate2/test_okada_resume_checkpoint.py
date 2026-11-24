#!/usr/bin/env python3
"""Byte-exact checkpoint/resume regression; only complete proofs can certify.

Includes a real P384 W18 partial Stage-A integration test, but does NOT certify d20.
"""
from __future__ import annotations
import hashlib
import json
import random
import subprocess
import tempfile
from pathlib import Path

import apm_okada_A_adapter as A
import apm_construct as Construct


def call(*args):
    return subprocess.run([str(a) for a in args], capture_output=True, text=True)


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def exact_proofs(gen, checker, tmp):
    rng = random.Random(20261118)
    passed = 0
    for trial in range(14):
        n = rng.randrange(6, 11)
        h = rng.randrange(2, 6)
        m = 3 * h
        cols = [tuple(g * h + rng.randrange(h) for g in range(3)) for _ in range(n)]
        if trial % 3 == 0:
            cols[1] = cols[0]
        graph = tmp / f'graph_{trial}.txt'
        graph.write_bytes(('\n'.join([f'{n} {m} {n}',
                        *(' '.join(map(str, c)) for c in cols),
                        *(str(i) for i in range(n))]) + '\n').encode('ascii'))
        w = (4, 8, 14, 18)[trial % 4]
        root = trial % 2
        legacy = tmp / f'legacy_{trial}.bin'
        result = call(gen, graph, w, root, 1, 1000000, 30, 'combined', '--hits', f'--proof={legacy}')
        assert result.returncode == 0, (result.stdout, result.stderr)
        reference = json.loads(result.stdout)
        proof = tmp / f'new_{trial}.bin'
        checkpoint = tmp / f'new_{trial}.state'
        graph_hash = digest(graph)
        engine_hash = digest(A.GEN_SRC)
        base = [gen, graph, w, root, 1, 1 + trial % 4, 30, 'combined',
                f'--proof={proof}', f'--checkpoint={checkpoint}',
                f'--graph-sha256={graph_hash}', f'--engine-sha256={engine_hash}',
                '--checkpoint-every=2']
        prev = 0
        chunks = 0
        while True:
            z = call(*base)
            assert z.returncode in (0, 3), (trial, z.stdout, z.stderr)
            item = json.loads(z.stdout)
            assert item['resumed_from_nodes'] == prev, (trial, prev, item)
            assert item['nodes'] >= prev
            assert item['nodes_this_run'] == item['nodes'] - prev
            if z.returncode == 3:
                assert item['nodes'] > prev
                # Simulate interrupted writes after the last committed snapshot.
                if chunks == 0:
                    with proof.open('ab') as f:
                        f.write(b'IGNORED_UNCOMMITTED_SUFFIX')
                prev = item['nodes']
                chunks += 1
                assert chunks < 2500, 'too many test resume chunks'
                continue
            assert item['nodes'] == reference['nodes']
            break
        assert proof.read_bytes() == legacy.read_bytes(), (trial, 'proof bytes changed')
        verified = call(checker, graph, proof, root, w, 1000000)
        assert verified.returncode == 0, (trial, verified.stderr)
        assert sorted(map(tuple, json.loads(verified.stdout)['hits'])) == sorted(map(tuple, reference['hits']))
        again = call(*base)
        assert again.returncode == 0 and json.loads(again.stdout)['nodes_this_run'] == 0
        passed += 1
    return passed


def tamper_and_reject(gen, tmp):
    n, h = 8, 3
    g = tmp / 'negative.txt'
    cols = [tuple(gidx * h + (i + gidx) % h for gidx in range(3)) for i in range(n)]
    g.write_bytes(('\n'.join([f'{n} {3*h} {n}', *(' '.join(map(str, v)) for v in cols),
                         *(str(i) for i in range(n))]) + '\n').encode('ascii'))
    p = tmp / 'negative.bin'
    state = tmp / 'negative.state'
    args = [gen, g, 18, 0, 1, 1, 30, 'combined', f'--proof={p}',
            f'--checkpoint={state}', f'--graph-sha256={digest(g)}',
            f'--engine-sha256={digest(A.GEN_SRC)}', '--checkpoint-every=1']
    first = call(*args)
    assert first.returncode == 3, (first.stdout, first.stderr)
    other_graph = list(args)
    other_graph[-3] = '--graph-sha256=' + '9' * 64
    wrong = call(*other_graph)
    assert wrong.returncode == 5 and 'mismatch' in wrong.stderr.lower()
    other_engine = list(args)
    other_engine[-2] = '--engine-sha256=' + '9' * 64
    wrong = call(*other_engine)
    assert wrong.returncode == 5 and 'mismatch' in wrong.stderr.lower()
    content = bytearray(p.read_bytes())
    assert content
    content[0] ^= 1
    p.write_bytes(content)
    wrong = call(*args)
    assert wrong.returncode == 5 and 'corrupt' in wrong.stderr.lower()


def real_p384_stage_a(tmp):
    doc = json.loads((Path(__file__).parent / 'example_384.json').read_text())
    doc['target_distance'] = 20
    _, _, _, _, cfg = Construct.make_spec(doc)
    destination = tmp / 'p384_w18'
    initial = A.run(cfg, destination, w=18, root_count=1,
                    node_limit=12, seconds_limit=15, workers=2)
    assert initial['status'] != 'PASS_COMPLETE_P_HALF_KERNEL_CATALOG'
    state = destination / 'okada_proofs' / 'X' / 'r00000.partial.state'
    assert state.exists(), 'the real W18 root did not save a checkpoint'
    previous = int(state.read_text().splitlines()[4].split()[0])
    second = A.run(cfg, destination, w=18, root_count=1,
                   node_limit=12, seconds_limit=15, workers=2)
    assert second['status'] != 'PASS_COMPLETE_P_HALF_KERNEL_CATALOG'
    current = int(state.read_text().splitlines()[4].split()[0])
    assert current > previous, (previous, current)
    assert not (destination / 'rooted' / 'X' / 'r00000.json').exists()
    assert A.verify_proof_package(cfg, destination, only_completed=True, w=18)['status'] == 'INCOMPLETE'
    return previous, current


def main():
    with tempfile.TemporaryDirectory(prefix='okada_resume_test_') as f:
        tmp = Path(f)
        gen, checker = A.binaries(tmp)
        count = exact_proofs(gen, checker, tmp)
        tamper_and_reject(gen, tmp)
        a, b = real_p384_stage_a(tmp)
        print('PASS_OKADA_RESUME_CHECKPOINT:', count, 'exact proof byte comparisons;',
              'tamper/rebinding rejected;', f'P384 W18 nodes continued {a} -> {b};',
              'no distance certification from partial data')


if __name__ == '__main__':
    main()
