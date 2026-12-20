"""Exact external-memory union closure. SQLite is scratch, not proof authority."""
from contextlib import contextmanager
import collections
import pathlib
import sqlite3
import tempfile

class DiskWords:
    def __init__(self, db, width, count, hist):
        self.db, self.width, self.count, self.hist = db, width, count, hist
    def __len__(self): return self.count
    def __iter__(self):
        for key, in self.db.execute('SELECT key FROM words ORDER BY w,key'):
            yield int.from_bytes(key, 'big')

@contextmanager
def compose_disk(circuits, w, n, directory, max_words=None):
    """Same exact closure and (weight, numeric mask) order as the RAM algorithm.

    Every union is built by prepending a disjoint circuit with smaller minimum.
    Since weight strictly increases, processing by increasing weight is sufficient.
    Only bounded batches of frontier masks are materialized. Scratch DB is deleted
    on exit; the original root/proof files are never modified.
    """
    if n < 1 or w < 1 or (max_words is not None and max_words < 0):
        raise ValueError('Invalid disk composition limits')
    width=(n+7)//8
    with tempfile.TemporaryDirectory(prefix='.apm-compose-',dir=directory) as tmp:
        db=sqlite3.connect(str(pathlib.Path(tmp)/'words.sqlite3'))
        try:
            db.execute('PRAGMA cache_size=-16384')
            db.execute('PRAGMA temp_store=FILE')
            db.execute('CREATE TABLE words(w INTEGER NOT NULL,key BLOB NOT NULL,minimum INTEGER NOT NULL,PRIMARY KEY(w,key)) WITHOUT ROWID')
            hist=collections.Counter(); count=0
            def insert(v,weight,minimum,kind):
                nonlocal count
                key=v.to_bytes(width,'big')
                cur=db.execute('INSERT OR IGNORE INTO words VALUES(?,?,?)',(weight,key,minimum))
                if cur.rowcount:
                    count+=1;hist[weight]+=1
                    if max_words and count>max_words:
                        raise MemoryError(f'EXACT_CATALOG_RESOURCE_LIMIT: >{max_words} {kind} (disk composition cap)')
            for i,support in enumerate(circuits,1):
                support=tuple(support)
                if not support or len(support)>w or len(set(support))!=len(support) or any(j<0 or j>=n for j in support):
                    raise ValueError('Invalid circuit support or weight')
                v=sum(1<<j for j in support)
                insert(v,len(support),min(support),'circuits')
                if i%100000==0:
                    db.commit();print(f'DISK_COMPOSE_CIRCUITS_READ={i} UNIQUE={count}',flush=True)
            db.commit()
            print(f'DISK_COMPOSE_CIRCUITS_COMPLETE={count} HIST={dict(sorted(hist.items()))}',flush=True)
            if count:
                minw=min(hist)
                if 2*minw<=w:
                    # Only small original circuits can be used for extensions.
                    db.execute('CREATE TABLE components(w INTEGER NOT NULL,minimum INTEGER NOT NULL,key BLOB NOT NULL,PRIMARY KEY(w,minimum,key)) WITHOUT ROWID')
                    db.execute('INSERT INTO components SELECT w,minimum,key FROM words WHERE w<=?',(w-minw,))
                    db.commit()
                    cweights=sorted(r[0] for r in db.execute('SELECT DISTINCT w FROM components'))
                    for fw in range(minw,w-minw+1):
                        last=None; scanned=0
                        while True:
                            if last is None:
                                batch=db.execute('SELECT key,minimum FROM words WHERE w=? ORDER BY key LIMIT 512',(fw,)).fetchall()
                            else:
                                batch=db.execute('SELECT key,minimum FROM words WHERE w=? AND key>? ORDER BY key LIMIT 512',(fw,last)).fetchall()
                            if not batch:break
                            for key,minimum in batch:
                                f=int.from_bytes(key,'big')
                                for cw in cweights:
                                    if fw+cw>w:break
                                    for ck,cm in db.execute('SELECT key,minimum FROM components WHERE w=? AND minimum<?',(cw,minimum)):
                                        c=int.from_bytes(ck,'big')
                                        if not f&c:insert(f|c,fw+cw,cm,'kernel words')
                            scanned+=len(batch);last=batch[-1][0];db.commit()
                            if scanned%10240==0:print(f'DISK_COMPOSE_WEIGHT={fw} SCANNED={scanned} WORDS={count}',flush=True)
                        if scanned:print(f'DISK_COMPOSE_WEIGHT_DONE={fw} SCANNED={scanned} WORDS={count}',flush=True)
            yield DiskWords(db,width,count,dict(sorted(hist.items())))
        finally:
            db.close()
