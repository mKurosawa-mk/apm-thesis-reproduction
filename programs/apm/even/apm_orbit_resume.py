"""Exact orbit materialization with authenticated, content-bound block reuse.

The optional HMAC key belongs to the operator running this exact engine. It
must be kept outside the output directory. Receipts are local cache entries;
canonical DFS replay and the independent orbit audit still run as before.
"""
import hashlib
import hmac
import json
from itertools import zip_longest
from concurrent.futures import ProcessPoolExecutor, as_completed
import os
from pathlib import Path
import shutil
import sqlite3
import struct
import tempfile
import time

import apm_kernel_catalog as K
import apm_orbit_catalog as O
from apm_compact_orbits import is_representative, orbit
from apm_process_metrics import snapshot


def load_key():
    path = os.environ.get('APM_ORBIT_CACHE_KEY_FILE')
    if not path:
        return None
    key = Path(path).read_bytes()
    if len(key) != 32:
        raise ValueError('APM orbit cache key must contain exactly 32 bytes')
    return key


def tag(payload, key):
    return hmac.digest(key, json.dumps(payload, sort_keys=True, separators=(',', ':')).encode(), 'sha256').hex()


def read_receipt(path, key, identity):
    if key is None:
        return None
    try:
        doc = json.loads(path.read_text(encoding='utf8'))
        signature = doc.pop('hmac')
        if hmac.compare_digest(tag(doc, key), signature) and doc['identity'] == identity:
            return doc
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        pass
    return None


def save_receipt(path, key, identity, **fields):
    doc = dict(identity=identity, **fields)
    K.atomic_json(path, dict(doc, hmac=tag(doc, key)))


def source_hashes():
    folder = Path(__file__).resolve().parent
    modules = ('apm_orbit_resume.py', 'apm_compact_orbits.py', 'apm_orbit_catalog.py',
               'apm_kernel_catalog.py', 'apm_okada_A_adapter.py', 'apm_d14_condition_solver.py',
               'okada_proof_checker.cpp')
    return {name: K.file_sha(folder / name) for name in modules}


def matches(path, digest):
    try:
        return K.file_sha(path) == digest
    except OSError:
        return False


def key_codec(n):
    # Use fixed-width big-endian encoding so BLOB order equals tuple order.
    code = 'H' if n <= 65536 else 'I'
    return {w: struct.Struct(f'>{w}{code}') for w in range(1, 19)}


def open_readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + '?mode=ro&immutable=1', uri=True)


def build_spool(db, paths, case, side, w, h, period, codec, progress):
    db.execute('PRAGMA cache_size=-16384')
    db.execute('CREATE TABLE supports(root INTEGER,key BLOB,PRIMARY KEY(root,key)) WITHOUT ROWID')
    db.execute('CREATE TABLE canonical(root INTEGER,key BLOB,PRIMARY KEY(root,key)) WITHOUT ROWID')
    pending = []
    count = represented = expanded = 0
    for root, path in paths.items():
        doc = K.verify_entry(path, side, root, case, w)
        for raw in doc['supports']:
            support = tuple(sorted(raw))
            key = codec[len(support)].pack(*support)
            db.execute('INSERT INTO canonical VALUES (?,?)', (root, key))
            count += 1
            if is_representative(support, h, period):
                represented += 1
                for member in orbit(support, h, period):
                    pending.append((member[0], codec[len(member)].pack(*member)))
                if len(pending) >= 4096:
                    db.executemany('INSERT INTO supports VALUES (?,?)', pending)
                    expanded += len(pending)
                    pending.clear()
            if count % 16384 == 0:
                progress('BUILD', root, count, represented, expanded, False)
        del doc
        progress('CANONICAL_ROOT', root, count, represented, expanded, True)
    db.executemany('INSERT INTO supports VALUES (?,?)', pending)
    expanded += len(pending)
    # Relational set difference, in both directions, with exact encoded keys.
    for root in paths:
        for first, second in (('canonical', 'supports'), ('supports', 'canonical')):
            if db.execute(f'SELECT key FROM {first} WHERE root=? EXCEPT '
                          f'SELECT key FROM {second} WHERE root=? LIMIT 1', (root, root)).fetchone():
                raise ValueError(f'Canonical orbit disagreement {side}:{root}')
    db.execute('DROP TABLE canonical')
    db.commit()
    progress('SPOOLED', None, count, represented, expanded, True)


def publish(out, db, side, roots, canonical, case, w, sym, block, codec, progress):
    h, period, order = (sym[k] for k in ('h', 'period', 'order'))
    for root in roots:
        if root in canonical:
            continue
        path = K.rooted_path(out, side, root)
        expected = db.execute('SELECT key FROM supports WHERE root=? ORDER BY length(key),key', (root,))
        if path.is_file():
            doc = K.verify_entry(path, side, root, case, w)
            got = sorted((codec[len(x)].pack(*sorted(x)) for x in doc['supports']), key=lambda k: (len(k), k))
            if any(a != b for a, b in zip_longest(got, (key for key, in expected))):
                raise ValueError(f'Existing derived root conflicts with orbit {side}:{root}')
        else:
            width = codec[1].size
            doc = {'complete': True, 'nodes': 0, 'nodes_total': 0, 'seconds': 0.0,
                   'supports': [codec[len(key)//width].unpack(key) for key, in expected],
                   'side': side, 'root': root, 'w': w, 'version': K.VERSION,
                   'domain_sha256': case['hash'],
                   'symmetry_provenance': {'version': O.VERSION, 'block': block, 'period': period,
                                           'order': order, 'domain_sha256': case['hash']}}
            doc['self_sha256'] = K.packed_sha(doc)
            K.atomic_json(path, doc)
        del doc
        progress('PUBLISH', root, None, None, None, False)


def close_block(out, side, block, case, w, sym, *, key=None, proof=None,
                versions=None, completed=0, hits=0):
    """Return (closed, reused). The caller owns this output and proof replay."""
    out = Path(out)
    h, period = sym['h'], sym['period']
    canonical = {r: K.rooted_path(out, side, r) for r in O.canonical_roots(block, h, period)}
    if not all(path.is_file() for path in canonical.values()):
        return False, False
    roots = range(block*h, (block+1)*h)
    paths = {str(r): K.rooted_path(out, side, r) for r in roots}
    folder = out / 'orbit_v4' / f'{side}-{block:02d}'
    folder.mkdir(parents=True, exist_ok=True)
    started = last = time.monotonic()

    def progress(phase, root, seen, reps, inserts, force):
        nonlocal last
        now = time.monotonic()
        if force or now-last >= 30:
            print('ORBIT_V4='+json.dumps(dict(stage='A', phase=phase, side=side, block=block, root=root,
                  canonical_supports=seen, orbit_representatives=reps, sqlite_new=inserts,
                  translated_duplicates=0 if inserts is not None else None,
                  elapsed_seconds=round(now-started, 2), supports_per_second=round(seen/max(now-started, .001), 2) if seen is not None else None,
                  free_disk_bytes=shutil.disk_usage(folder).free, completed_blocks=completed+int(phase in ('COMPLETE','CACHE_HIT')),
                  cache_hits=hits+int(phase=='CACHE_HIT'), **snapshot())), flush=True)
            last = now

    progress('START', None, None, None, None, True)
    if key is not None and proof is None:
        raise ValueError('Persistent reuse requires canonical proof identities')
    identity = None
    completed_path = folder / 'completed.json'
    spool_path = folder / 'spool.json'
    if key is not None:
        # Compute this after independent proof replay; include the compressed
        # trace bytes to bind the record to the exact verified proof package.
        identity = dict(side=side, block=block, weight=w, symmetry=sym,
                        domain=case['hash'], sources=versions or source_hashes(),
                        graph=proof['graph'], seed=proof['seed'],
                        canonical={str(root): [K.file_sha(path), K.file_sha(proof['traces'][root])]
                                   for root, path in canonical.items()})
        receipt = read_receipt(completed_path, key, identity)
        if receipt and set(receipt.get('roots', {})) == paths.keys() and all(
                matches(path, receipt['roots'][name]) for name, path in paths.items()):
            progress('CACHE_HIT', None, None, None, None, True)
            return True, True

    codec = key_codec(len(case['cols']))
    receipt = read_receipt(spool_path, key, identity)
    with tempfile.TemporaryDirectory(prefix='build-', dir=folder) as scratch:
        # A sealed spool survives interrupted publication. Unsealed SQLite
        # files are ignored; recomputation is confined to this one block.
        db_path = folder / 'sealed.sqlite3'
        if receipt and matches(db_path, receipt.get('sha256')):
            progress('RESUME_PUBLISH', None, None, None, None, True)
        else:
            pending = Path(scratch) / 'supports.sqlite3'
            db = sqlite3.connect(pending)
            try:
                build_spool(db, canonical, case, side, w, h, period, codec, progress)
            finally:
                db.close()
            if key is not None:
                digest = K.file_sha(pending)
                os.replace(pending, db_path)
                save_receipt(spool_path, key, identity, sha256=digest)
            else:
                db_path = pending
        db = open_readonly(db_path)
        try:
            publish(out, db, side, roots, canonical, case, w, sym, block, codec, progress)
        finally:
            db.close()
        if key is not None:
            hashes = {name: K.file_sha(path) for name, path in paths.items()}
            if any(hashes[root] != source[0] for root, source in identity['canonical'].items()):
                raise ValueError('Canonical root changed during orbit materialization')
            save_receipt(completed_path, key, identity, roots=hashes)
            db_path.unlink(missing_ok=True)
            spool_path.unlink(missing_ok=True)
    progress('COMPLETE', None, None, None, None, True)
    return True, False


def run_block(job, completed=0, hits=0):
    out, side, block, case, w, sym, key, proof, versions = job
    closed, reused = close_block(out,side,block,case,w,sym,key=key,proof=proof,
                                 versions=versions,completed=completed,hits=hits)
    if not closed:
        raise ValueError(f'Missing verified canonical files {side}:{block}')
    return reused


def close_completed_blocks(jobs, workers=1):
    if workers not in (1, 2):
        raise ValueError('APM orbit block workers must be 1 or 2')
    hits = 0
    if workers == 1:
        for completed, job in enumerate(jobs):
            hits += run_block(job,completed,hits)
    else:
        # Blocks own disjoint rooted files and SQLite databases. Keep this
        # independent of DFS workers: concurrent large roots compete for RAM/I/O.
        with ProcessPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(run_block,job) for job in jobs]
            for completed, future in enumerate(as_completed(futures),1):
                hits += future.result()
                print(f'ORBIT_V4_BLOCKS completed={completed}/{len(jobs)} cache_hits={hits}',flush=True)
    return hits
