"""Bounded-memory helpers for the isolated high-weight DABC retry."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import apm_stream_catalog as stream_catalog


class RepresentativeMembership:
    def __init__(self, words, n):
        self.words = words
        self.n = n
        self.width = (n + 7) // 8

    def __contains__(self, mask):
        if not 0 < mask < (1 << self.n):
            return False
        key = mask.to_bytes(self.width, 'big')
        return self.words.db.execute(
            'SELECT 1 FROM reps WHERE side=? AND w=? AND key=?',
            (self.words.side, mask.bit_count(), key),
        ).fetchone() is not None


class CheckedGroups:
    def __init__(self, db):
        self.db = db
        self.count = 0

    def __contains__(self, group):
        side, mask, correction = group
        return self.db.execute(
            'SELECT 1 FROM seen WHERE side=? AND mask=? AND correction=?',
            (side, hex(mask), hex(correction)),
        ).fetchone() is not None

    def add(self, group):
        side, mask, correction = group
        self.db.execute('INSERT INTO seen VALUES (?,?,?)', (side, hex(mask), hex(correction)))
        self.count += 1
        if self.count % 10000 == 0:
            self.db.commit()


@contextmanager
def checked_groups(directory):
    with TemporaryDirectory(prefix='.apm-c-groups-', dir=directory) as tmp:
        db = sqlite3.connect(Path(tmp) / 'groups.sqlite3')
        try:
            db.execute('PRAGMA cache_size=-16384')
            db.execute('CREATE TABLE seen(side TEXT, mask TEXT, correction TEXT, '
                       'PRIMARY KEY(side,mask,correction)) WITHOUT ROWID')
            yield CheckedGroups(db)
        finally:
            db.close()


@contextmanager
def audited_catalog(path, model, config, threshold, orbit, directory, *,
                    column_builder, verify_geometry):
    """Recheck full ordered support stream, exact orbits and membership from disk."""
    modulus = config['P'] // 2
    explicit_columns = {side: column_builder(config['seed'], modulus, side) for side in 'XZ'}
    for side in 'XZ':
        if tuple(explicit_columns[side]) != tuple(model['colsB'][side]):
            raise ValueError(f'C_BASE_COLUMN_MISMATCH_{side}')
    if orbit is not None:
        verify_geometry(config, orbit)
    check_model = {**model, 'colsB': explicit_columns}
    with stream_catalog.prepare(path, check_model, config, threshold, directory) as result:
        representatives, replayed_orbit, counts = result
        if replayed_orbit != orbit:
            raise ValueError('ORBIT_REPRESENTATIVE_MISMATCH')
        membership = {side: RepresentativeMembership(words, model['n'])
                      for side, words in representatives.items()}
        yield membership, counts
