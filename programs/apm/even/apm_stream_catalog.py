"""Bounded-memory reader for the canonical K.run JSON catalog, and exact disk orbits."""
import contextlib, hashlib, json, pathlib, sqlite3, tempfile
import apm_obstacle_orbits as OO
import apm_d14_condition_solver as S

class Reader:
    def __init__(self, f):
        self.f=f; self.buf=''; self.i=0; self.eof=False
    def fill(self):
        self.buf=self.buf[self.i:]; self.i=0
        more=self.f.read(65536); self.buf+=more; self.eof=not more
    def peek(self):
        while True:
            while self.i<len(self.buf) and self.buf[self.i].isspace():self.i+=1
            if self.i<len(self.buf):return self.buf[self.i]
            if self.eof:return ''
            self.fill()
    def expect(self,c):
        if self.peek()!=c:raise ValueError('Malformed canonical catalog: expected '+c)
        self.i+=1
    def value(self):
        if not self.peek():raise ValueError('Unexpected catalog EOF')
        try: v,j=json.JSONDecoder().raw_decode(self.buf,self.i)
        except json.JSONDecodeError:
            self.fill()
            v,j=json.JSONDecoder().raw_decode(self.buf,self.i)
        self.i=j;return v

def iter_supports(path):
    with pathlib.Path(path).open('r',encoding='utf8') as f:
        r=Reader(f);r.expect('{')
        for side in 'XZ':
            if r.value()!=side:raise ValueError('Invalid canonical side order')
            r.expect(':');r.expect('[')
            if r.peek()!=']':
                while True:
                    v=r.value();yield side,v
                    if r.peek()==']':break
                    r.expect(',')
            r.expect(']')
            if side=='X':r.expect(',')
        r.expect('}')
        if r.peek():raise ValueError('Trailing catalog data')

class OrderedWords:
    ordered_unique=True
    def __init__(self, db, side, count):self.db,self.side,self.count=db,side,count
    def __len__(self):return self.count
    def __iter__(self):
        for key, in self.db.execute('SELECT key FROM reps WHERE side=? ORDER BY w,key',(self.side,)):
            yield int.from_bytes(key,'big')

@contextlib.contextmanager
def prepare(path,model,config,threshold,directory,expected_low=None):
    """Check all supports and order, then remove exact complete translation orbits.
    Every unique input support is removed exactly once, by an actual membership
    test. Missing orbit members fail closed. No probabilistic deduplication.
    """
    n=model['n']; width=(n+7)//8; h=config['P']//2
    cert=OO.translation(config); order=cert['projected_order']; shifts=cert['column_shifts']
    with tempfile.TemporaryDirectory(prefix='.apm-stream-catalog-',dir=directory) as tmp:
        db=sqlite3.connect(str(pathlib.Path(tmp)/'catalog.sqlite3'))
        try:
            db.execute('PRAGMA cache_size=-16384');db.execute('PRAGMA temp_store=FILE')
            for table in ('pending','reps'):
                db.execute(f'CREATE TABLE {table}(side TEXT NOT NULL,w INTEGER NOT NULL,key BLOB NOT NULL,PRIMARY KEY(side,w,key)) WITHOUT ROWID')
            counts={s:dict(full=0,representatives=0,doubled_full=0,doubled_representatives=0) for s in 'XZ'}
            low={s:set() for s in 'XZ'};prev={s:None for s in 'XZ'};total=0
            for side,support in iter_supports(path):
                if not isinstance(support,list) or not 1<=len(support)<=max(12,threshold) or any(type(j) is not int or j<0 or j>=n for j in support) or support!=sorted(set(support)):
                    raise ValueError('Invalid catalog support')
                w=len(support);v=sum(1<<j for j in support);key=v.to_bytes(width,'big')
                if prev[side] is not None and (w,key)<=prev[side]:raise ValueError('Duplicate or unordered catalog support')
                prev[side]=(w,key)
                if S.matvec(model['colsB']['Z' if side=='X' else 'X'],v):raise ValueError('Catalog support syndrome nonzero')
                if w in (2,4) and expected_low is not None:low[side].add(tuple(support))
                if w>threshold:continue
                db.execute('INSERT INTO '+('pending' if order>1 else 'reps')+' VALUES(?,?,?)',(side,w,key))
                counts[side]['full']+=1;counts[side]['doubled_full']+=int(w<=threshold//2);total+=1
                if total%100000==0:
                    db.commit();print(f'STREAM_CATALOG_READ={total}',flush=True)
            db.commit()
            if expected_low is not None and low!=expected_low:raise ValueError('Complete rooted catalog contradicts algebraic W2/W4')
            for side in 'XZ':
                if order>1:
                    while True:
                        row=db.execute('SELECT w,key FROM pending WHERE side=? ORDER BY w,key LIMIT 1',(side,)).fetchone()
                        if row is None:break
                        w,key=row;p=int.from_bytes(key,'big');q=p;steps=0
                        while True:
                            if q<p:raise ValueError('Invalid orbit minimum')
                            cur=db.execute('DELETE FROM pending WHERE side=? AND w=? AND key=?',(side,w,q.to_bytes(width,'big')))
                            if cur.rowcount!=1:raise ValueError('Full base catalog not closed under physical translation')
                            steps+=1;q=OO.move(q,h,shifts)
                            if q==p:break
                            if steps>=order:raise ValueError('Invalid projected orbit order')
                        db.execute('INSERT INTO reps VALUES(?,?,?)',(side,w,key))
                        counts[side]['representatives']+=1
                        counts[side]['doubled_representatives']+=int(w<=threshold//2)
                        if counts[side]['representatives']%10000==0:
                            db.commit();print(f'STREAM_ORBITS side={side} representatives={counts[side]["representatives"]}',flush=True)
                else:
                    counts[side]['representatives']=counts[side]['full'];counts[side]['doubled_representatives']=counts[side]['doubled_full']
                db.commit()
            reps={s:OrderedWords(db,s,counts[s]['representatives']) for s in 'XZ'}
            cert['counts']=counts;cert['representative_sha256']={s:OO.representative_digest(reps[s]) for s in 'XZ'}
            report=cert if any(counts[s]['full']!=len(reps[s]) for s in 'XZ') else None
            yield reps,report,{s:counts[s]['full'] for s in 'XZ'}
        finally:db.close()
