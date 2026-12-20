"""Exact bounded-memory scratch store for orbit supports; no proof authority.

Each key is an injective big-endian sequence of fixed-width indices.
The spill DB is scratch only, regenerated from verified source roots.
"""
import collections
import pathlib
import sqlite3
import struct
import tempfile


class OrbitSpool:
    def __init__(self, directory, n, limit=100_000):
        if not 0 < n <= 2**32 or limit < 0:
            raise ValueError('Invalid orbit spool dimensions')
        self.directory = pathlib.Path(directory)
        self.code = 'H' if n <= 65536 else 'I'
        self.width = struct.calcsize(self.code)
        self.n = n
        self.limit = limit
        self.buckets = collections.defaultdict(set)
        self.count = 0
        self.tmp = None
        self.db = None

    def __enter__(self):
        return self

    def __exit__(self, typ, val, tb):
        try:
            if self.db is not None:
                self.db.close()
        finally:
            if self.tmp is not None:
                self.tmp.cleanup()
        return False

    def encode(self, support):
        # Callers pass validated, sorted supports. Do not silently normalize.
        return struct.pack('>'+str(len(support))+self.code, *support)

    def decode(self, key):
        return struct.unpack('>'+str(len(key)//self.width)+self.code, key)

    def _spill(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='.apm-orbit-spool-', dir=self.directory)
        self.db = sqlite3.connect(str(pathlib.Path(self.tmp.name)/'supports.sqlite3'))
        self.db.execute('PRAGMA cache_size=-8192')
        self.db.execute('PRAGMA temp_store=FILE')
        self.db.execute('CREATE TABLE supports(root INTEGER NOT NULL, key BLOB NOT NULL, PRIMARY KEY(root,key)) WITHOUT ROWID')
        self.db.executemany('INSERT INTO supports VALUES(?,?)',
                            ((r,k) for r,keys in self.buckets.items() for k in keys))
        self.buckets.clear()

    def add(self, support):
        root = support[0]
        key = self.encode(support)
        if self.db is None:
            bucket = self.buckets[root]
            if key in bucket:
                return
            bucket.add(key)
            self.count += 1
            if self.count > self.limit:
                self._spill()
        else:
            self.db.execute('INSERT OR IGNORE INTO supports VALUES(?,?)', (root,key))

    def keys(self, root):
        """Only a single target root is materialized; caller owns the set."""
        if self.db is None:
            return self.buckets.get(root, set())
        return {key for key, in self.db.execute('SELECT key FROM supports WHERE root=?', (root,))}

    def matches(self, root, supports):
        # Exact equality, including every distinct support. Existing verifier
        # independently checks syndrome and minimality before this comparison.
        return self.keys(root) == {self.encode(s) for s in supports}
