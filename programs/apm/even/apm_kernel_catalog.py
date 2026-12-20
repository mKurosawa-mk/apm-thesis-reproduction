#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Complete rooted circuit catalog for ker(B_opp) through weight 12.

Separate from coefficient construction. A root task explores support-minimal
kernel sets (matroid circuits), NOT coefficient directions. All nonminimal
kernel supports of weight<=12 are recovered as disjoint unions of circuits.
Runs on arbitrary J,L,P half-lift models built by apm_d14_condition_solver.
Root-level checkpoints include SHA and a matrix-domain SHA. Export is
refused until every root on both X,Z sides is COMPLETE.
"""
from __future__ import annotations
import argparse,collections,concurrent.futures,gzip,hashlib,itertools,json,os,pathlib,tempfile,time
import apm_d14_condition_solver as solver
from apm_disk_compose import compose_disk

VERSION='APM_GENERAL_ROOT_CIRCUITS_20261029_v2_INDEPENDENT_RESUME'
_CTX={}

def packed_sha(obj):
    # Same canonical bytes as json.dumps; avoid a full string + UTF-8 copy.
    h=hashlib.sha256()
    encoder=json.JSONEncoder(sort_keys=True,separators=(',',':'))
    for chunk in encoder.iterencode(obj):h.update(chunk.encode('utf8'))
    return h.hexdigest()


def file_sha(path):
    h=hashlib.sha256()
    with pathlib.Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1<<20),b''):h.update(chunk)
    return h.hexdigest()
def atomic_json(path, obj):
    path=pathlib.Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf8',dir=path.parent,prefix='.apm-',delete=False) as fp:
        json.dump(obj,fp,sort_keys=True,separators=(',',':'))
        fp.write('\n');tmp=pathlib.Path(fp.name)
    os.replace(tmp,path)

def vec_columns(model,side):
    opp='Z' if side=='X' else 'X'
    cols=model['colsB'][opp]
    return cols

def case_identity(model,side):
    return packed_sha({'version':VERSION,'side':side,'n':model['n'],
                       'm':model['m'],'B':model['B'+('Z' if side=='X' else 'X')]})

def incidence(cols,m):
    checks=[[] for _ in range(m)]
    for j,v in enumerate(cols):
        for r in solver.bit_positions(v):checks[r].append(j)
    return checks

class Cutoff(Exception):pass

def reduce_basis(v, pivots):
    """Reduce one column against an independent GF(2) echelon basis."""
    for pv in pivots:
        if (v >> (pv.bit_length()-1)) & 1:
            v ^= pv
    return v


def insert_basis(reduced, pivots):
    """Maintain distinct leading pivots, decreasing order."""
    return tuple(sorted((*pivots, reduced), key=int.bit_length, reverse=True))


def enumerate_circuits_root(cols,checks,root,max_weight,group_masks=(),node_limit=0,
                            seconds_limit=0,cache_max=100000,progress=None):
    """Exact circuit DFS: independent prefixes only, resumable explicit stack.

    A minimal nonzero dependent set (circuit) has EVERY proper subset
    independent. Thus if a new column is dependent on an independent prefix,
    it completes a circuit iff the XOR of ALL chosen columns becomes zero.
    No dependent nonzero-syndrome prefix can be part of a circuit.
    """
    n=len(cols); start=time.monotonic(); nodes=0
    if progress:
        stack=[(tuple(item[0]),int(item[1]),tuple(item[2])) for item in progress['stack']]
        found={tuple(x) for x in progress['found']}
        seen=set(int(x) for x in progress.get('seen',[]))
        total=int(progress.get('nodes_total',0))
    else:
        # (selected indices, selected-column XOR, independent pivot basis)
        stack=[((root,),cols[root],(cols[root],) if cols[root] else ())]
        found=set();seen=set();total=0
    while stack:
        if node_limit and nodes>=node_limit:break
        if seconds_limit and (nodes&4095)==0 and time.monotonic()-start>=seconds_limit:break
        sel,syn,pivots=stack.pop()
        nodes+=1;total+=1
        if syn==0:
            found.add(tuple(sorted(sel)))
            continue
        if len(sel)>=max_weight:continue
        selbits=sum(1<<i for i in sel)
        if cache_max:
            if selbits in seen:continue
            if len(seen)<cache_max:seen.add(selbits)
        if any((syn&gm).bit_count()>max_weight-len(sel) for gm in group_masks):continue
        best=None
        # Any odd check must be touched by some remaining column.
        for r in solver.bit_positions(syn):
            choices=[j for j in checks[r] if j>root and not (selbits>>j)&1]
            if not choices:
                best=[];break
            if best is None or len(choices)<len(best):
                best=choices
                if len(best)==1:break
        if not best:continue
        for j in reversed(best):
            red=reduce_basis(cols[j],pivots)
            if not red:
                # The selected prefix is independent, hence the full selected
                # set is a circuit exactly when its syndrome becomes zero.
                if (syn^cols[j])==0:
                    found.add(tuple(sorted((*sel,j))))
                continue
            stack.append((sel+(j,),syn^cols[j],insert_basis(red,pivots)))
    complete=not stack
    result={'complete':complete,'nodes':nodes,'nodes_total':total,
            'seconds':round(time.monotonic()-start,3),
            'supports':[list(x) for x in sorted(found,key=lambda y:(len(y),y))]}
    if not complete:
        result['cutoff']='node limit' if node_limit and nodes>=node_limit else 'time limit'
        result['progress']={'stack':[[list(sel),syn,list(pivots)] for sel,syn,pivots in stack],
                            'found':result['supports'],
                            'seen':list(seen),'nodes_total':total}
    return result


def progress_path(out,side,root):
    return out/'progress'/side/f'r{root:05}.json.gz'


def atomic_gzip_json(path,obj):
    path=pathlib.Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('wb',dir=path.parent,prefix='.apm-',delete=False) as tmp:
        temp=pathlib.Path(tmp.name)
        with gzip.GzipFile(fileobj=tmp,mode='wb',compresslevel=5) as gz:
            encoder=json.JSONEncoder(sort_keys=True,separators=(',',':'))
            # Batch small encoder fragments to avoid a gzip call per token.
            chunks=[];size=0
            for chunk in encoder.iterencode(obj):
                chunks.append(chunk);size+=len(chunk)
                if size>=65536:
                    gz.write(''.join(chunks).encode('utf8'));chunks.clear();size=0
            if chunks:gz.write(''.join(chunks).encode('utf8'))
    os.replace(temp,path)



def verified_progress(path,side,root,case,w):
    with gzip.open(path,'rt',encoding='utf8') as fin:doc=json.load(fin)
    sig=doc.pop('self_sha256',None)
    if sig!=packed_sha(doc) or doc.get('side')!=side or doc.get('root')!=root or doc.get('w')!=w or doc.get('domain_sha256')!=case['hash'] or doc.get('version')!=VERSION:
        raise ValueError(f'Invalid or foreign progress checkpoint {side}:{root}')
    return doc['state']


def run_root(job):
    side,root,w,node_limit,time_limit,cache_max,outstr=job[:7]
    structural=bool(job[7]) if len(job)>7 else False
    case=_CTX[side]
    out=pathlib.Path(outstr)
    progress_file=progress_path(out,side,root)
    progress=verified_progress(progress_file,side,root,case,w) if progress_file.exists() else None
    if structural:
        from apm_structural_a import enumerate_circuits_root_structural
        engine=enumerate_circuits_root_structural
    else:
        engine=enumerate_circuits_root
    r=engine(case['cols'],case['checks'],root,w,case['groups'],node_limit,time_limit,cache_max,progress)
    state=r.pop('progress',None)
    r.update({'side':side,'root':root,'w':w,'version':VERSION,'domain_sha256':case['hash']})
    if r['complete']:
        r['self_sha256']=packed_sha(r)
        atomic_json(rooted_path(out,side,root),r)
        progress_file.unlink(missing_ok=True)
    else:
        cp={'side':side,'root':root,'w':w,'version':VERSION,
            'domain_sha256':case['hash'],'state':state}
        cp['self_sha256']=packed_sha(cp)
        atomic_gzip_json(progress_file,cp)
    return {k:v for k,v in r.items() if k!='supports'}

def init_worker(cases):
    global _CTX
    _CTX=cases

def rooted_path(out,side,root):return out/'rooted'/side/f'r{root:05}.json'

def verify_entry(f,side,root,case,w):
    with f.open('r',encoding='utf8') as fp:r=json.load(fp)
    if r.get('self_sha256')!=packed_sha({k:v for k,v in r.items() if k!='self_sha256'}):raise ValueError(f'Corrupt root {side}:{root}')
    if r.get('complete') is not True or r['side']!=side or r['root']!=root or r['domain_sha256']!=case['hash'] or r['w']!=w:
        raise ValueError(f'Incomplete, foreign or wrong weight root {side}:{root}')
    if any(not (0<len(s)<=w) or len(set(s))!=len(s) or min(s)!=root or
           solver.matvec(case['cols'],sum(1<<j for j in s)) or
           len(solver.row_basis(case['cols'][j] for j in s[:-1]))!=len(s)-1
           for s in r['supports']):
        raise ValueError(f'Bad kernel support root {side}:{root}')
    return r

def compose_small_kernels(circuits,w,max_words=None):
    """Exact disjoint-union closure, with strictly decreasing minimum column.

    Any disjoint decomposition has distinct minimum columns. Prepending its
    components in decreasing-minimum order reaches every union. Deduplication
    is safe because admissible extensions depend only on the current support.
    No circuit, root, syndrome, or certificate semantics are changed.
    """
    from bisect import bisect_left
    # The caller provides verified nonempty supports of weight <= w.
    bits=set()
    for support in circuits:
        support=tuple(support)
        v=sum(1<<j for j in support)
        weight=v.bit_count()
        if not weight or weight!=len(support) or weight>w:
            raise ValueError('Invalid circuit support or weight')
        bits.add(v)
        if max_words and len(bits)>max_words:
            raise MemoryError(f'EXACT_CATALOG_RESOURCE_LIMIT: >{max_words} circuits (early exact cap)')
    if not bits:return []
    min_weight=min(v.bit_count() for v in bits)
    if 2*min_weight>w:
        return sorted(bits,key=lambda v:(v.bit_count(),v))
    # Buckets only for circuits which can participate in some union. Order by
    # lowest set bit (monotone in minimum column); a binary search skips all
    # ineligible orientations, including equal minima (necessarily overlap).
    active=collections.defaultdict(list)
    frontier=[]
    for v in bits:
        cw=v.bit_count()
        if cw+min_weight<=w:
            active[cw].append(v);frontier.append(v)
    buckets=[]
    for cw,group in sorted(active.items()):
        group.sort(key=lambda v:v & -v)
        buckets.append((cw,[v & -v for v in group],group))
    round_index=0
    while frontier:
        round_index+=1
        if w>=14:
            print(f'KERNEL_COMPOSE_ROUND={round_index} FRONTIER={len(frontier)} '
                  f'WORDS={len(bits)} LIMIT={max_words}',flush=True)
        nxt=[]
        for fi,f in enumerate(frontier):
            if w>=14 and fi>0 and fi%1000==0:
                print(f'KERNEL_COMPOSE_PROGRESS={fi}/{len(frontier)} '
                      f'WORDS={len(bits)}',flush=True)
            fw=f.bit_count();fm=f & -f
            for cw,mins,group in buckets:
                total=fw+cw
                if total>w:break
                end=bisect_left(mins,fm)
                for c in itertools.islice(group,end):
                    if f&c:continue
                    q=f|c
                    if q not in bits:
                        if max_words and len(bits)>=max_words:
                            raise MemoryError(f'EXACT_CATALOG_RESOURCE_LIMIT: >{max_words} kernel words')
                        bits.add(q)
                        # Terminal weights never need to be scanned again.
                        if total+min_weight<=w:nxt.append(q)
        frontier=nxt
    return sorted(bits,key=lambda v:(v.bit_count(),v))


def cases_for_model(model):
    cases={}
    for side in ('X','Z'):
        cols=vec_columns(model,side)
        checks=incidence(cols,model['m'])
        groups=[]
        if model['seed_config']:
            P=model['seed_config']['P'];J=model['seed_config']['J'];h=P//2
            if all((v & (((1<<h)-1)<<(r*h))).bit_count()<=1
                   for v in cols for r in range(J)):
                groups=[((1<<h)-1)<<(r*h) for r in range(J)]
        cases[side]={'cols':cols,'checks':checks,'groups':groups,
                     'hash':case_identity(model,side)}
    return cases

def run(data,out,w=12,workers=1,start_root=0,root_count=0,node_limit=0,
        seconds_limit=0,cache_max=100000,export_only=False,progress_every=25,
        max_composed_words=None, _closed_orbit_source=None):
    model=solver.parse_model(data);n=model['n']
    if w<1 or w>18:raise ValueError('weight must be 1..18')
    out=pathlib.Path(out);cases=cases_for_model(model)
    roots=range(start_root,min(n,start_root+root_count)) if root_count else range(start_root,n)
    queued=[]
    for side in ('X','Z'):
        for r in roots:
            path=rooted_path(out,side,r)
            if path.exists():verify_entry(path,side,r,cases[side],w)
            elif not export_only:queued.append((side,r,w,node_limit,seconds_limit,cache_max,str(out)))
    print(f'ROOTS_QUEUED={len(queued)} of {2*n} WMAX={w} WORKERS={workers}',flush=True)
    incomplete=[]
    if queued:
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers,initializer=init_worker,initargs=(cases,)) as pool:
            jobs={pool.submit(run_root,j):(j[0],j[1]) for j in queued}
            for k,fut in enumerate(concurrent.futures.as_completed(jobs),1):
                side,r=jobs[fut];ans=fut.result()
                if not ans['complete']:incomplete.append([side,r,ans['cutoff']])
                if k<=5 or k%progress_every==0 or not ans['complete']:
                    print(f'ROOT={side}:{r} status={"COMPLETE" if ans["complete"] else "INCOMPLETE"} '
                          f'nodes={ans["nodes"]} cumulative={ans["nodes_total"]} seconds={ans["seconds"]} PROGRESS={k}/{len(queued)}',flush=True)
    if _closed_orbit_source is not None and not (export_only and start_root == n):
        raise ValueError('Closed orbit source requires export-only after complete proof replay')
    count_completed={};case_hashes={side:cases[side]['hash'] for side in ('X','Z')}
    # verify_entry proves min(support)==root. Consequently duplicate supports
    # cannot occur between distinct root files; exact per-root dedup suffices.
    # Never accumulate the whole partial catalog merely to report root counts.
    for side in ('X','Z'):
        if _closed_orbit_source is not None:
            count_completed[side]=n
            continue
        completed=0
        for root in range(n):
            p=rooted_path(out,side,root)
            if not p.is_file():continue
            c=verify_entry(p,side,root,cases[side],w)
            seen=set()
            for support in c['supports']:
                t=tuple(support)
                if t in seen:raise ValueError('Duplicated circuit')
                seen.add(t)
            completed+=1
            del c,seen
        count_completed[side]=completed
    full=all(v==n for v in count_completed.values())
    report={'status':'PASS_COMPLETE_P_HALF_KERNEL_CATALOG' if full and w in (12,14,16,18) else 'PARTIAL_OR_LOWER_WEIGHT_CATALOG',
            'version':VERSION,'n':n,'m':model['m'],'max_weight':w,
            'root_counts':count_completed,'expected_roots_per_side':n,
            'incomplete_on_this_run':incomplete[:15],'case_hashes':case_hashes,
            'source_seed_sha256':packed_sha(model['seed_config']),
            'warnings':['The catalog applies ONLY to the supplied seed and B_X/B_Z.',
                        'Completeness requires all 2*n rooted tasks at the recorded max_weight.']}
    if full and w in (12,14,16,18):
        # Complete kernel words, NOT just circuits, are needed by the affine
        # lift + stabilizer-quotient analysis. For W18 this set can be enormous.
        # An explicit cap is a RESOURCE INCOMPLETENESS, never a positive proof.
        # W12 retains the legacy behavior; W>=14 uses a safe finite default.
        cap=max_composed_words if max_composed_words is not None else (None if w==12 else 200000)
        report['max_composed_words']=cap
        catalog_path=out/'APM_COMPLETE_KERNEL_CATALOG.json'
        temp=None
        try:
            # One side at a time: consume rooted files lazily, then write the
            # sorted exact closure as the original canonical JSON byte format.
            with tempfile.NamedTemporaryFile('w',encoding='utf8',newline=None,dir=out,prefix='.apm-catalog-',delete=False) as fp:
                temp=pathlib.Path(fp.name)
                fp.write('{')
                for side in ('X','Z'):
                    count=[0]
                    def circuits():
                        count[0]=0
                        if _closed_orbit_source is not None:
                            for support in _closed_orbit_source(side):
                                count[0]+=1
                                yield support
                            return
                        for root in range(n):
                            doc=verify_entry(rooted_path(out,side,root),side,root,cases[side],w)
                            count[0]+=len(doc['supports'])
                            yield from doc['supports']
                    from contextlib import closing, nullcontext
                    split_stats = {}
                    if w >= 14:
                        from apm_split_closure import compose_words
                        context = closing(compose_words(circuits, w, n, out,
                                                       max_words=cap, stats=split_stats))
                    else:
                        context = nullcontext(compose_small_kernels(circuits(), w, max_words=cap))
                    hist = collections.Counter()
                    with context as words:
                        if side == 'Z':
                            fp.write(',')
                        fp.write('"' + side + '":[')
                        for i, v in enumerate(words):
                            if i:
                                fp.write(',')
                            hist[v.bit_count()] += 1
                            fp.write(json.dumps(list(solver.bit_positions(v)), separators=(',', ':')))
                        fp.write(']')
                    report['side_' + side + '_circuit_count'] = count[0]
                    report['side_' + side + '_kernel_count'] = sum(hist.values())
                    report['side_' + side + '_weight_histogram'] = dict(sorted(hist.items()))
                    if split_stats:
                        report['side_' + side + '_composer'] = split_stats
                    del words
                fp.write('}\n')
            os.replace(temp,catalog_path)
            report['catalog_path']=str(catalog_path)
            report['catalog_sha256']=file_sha(catalog_path)
        except MemoryError as exc:
            report['status']='UNDECIDED_RESOURCE_LIMIT'
            report['resource_reason']=str(exc)
            report['catalog_sha256']=None
            catalog_path.unlink(missing_ok=True)
        finally:
            if temp is not None:temp.unlink(missing_ok=True)
    atomic_json(out/'APM_KERNEL_CATALOG_REPORT.json',report)
    print('FINAL='+report['status'])
    print('ROOT_COUNTS='+json.dumps(count_completed))
    return report


def selftest():
    import random
    rng=random.Random(741)
    for rep in range(30):
        n=rng.randint(3,9);m=rng.randint(2,4)
        cols=[rng.randrange(1<<m) for _ in range(n)]
        checks=incidence(cols,m);circuits=set()
        for root in range(n):
            r=enumerate_circuits_root(cols,checks,root,8,cache_max=1000)
            assert r['complete']
            circuits.update(map(tuple,r['supports']))
        got=set(compose_small_kernels(circuits,8))
        target=set()
        for v in range(1,1<<n):
            if v.bit_count()<=8 and solver.matvec(cols,v)==0:target.add(v)
        assert target==got,('mismatch',rep,n,cols,target-got,got-target)
    print('SELFTEST=PASS rooted circuits + disjoint union vs 30 brute kernels')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--self-test',action='store_true');ap.add_argument('--input',type=pathlib.Path)
    ap.add_argument('--out',type=pathlib.Path)
    ap.add_argument('--max-weight',type=int,default=12)
    ap.add_argument('--workers',type=int,default=1)
    ap.add_argument('--start-root',type=int,default=0)
    ap.add_argument('--root-count',type=int,default=0)
    ap.add_argument('--node-limit',type=int,default=0)
    ap.add_argument('--seconds-limit',type=float,default=0)
    ap.add_argument('--cache-max',type=int,default=100000)
    ap.add_argument('--progress-every',type=int,default=25)
    ap.add_argument('--export-only',action='store_true')
    args=ap.parse_args()
    if args.self_test:selftest();return
    if not args.input or not args.out:ap.error('--input and --out required')
    run(json.loads(args.input.read_text(encoding='utf8')),args.out,args.max_weight,args.workers,
        args.start_root,args.root_count,args.node_limit,args.seconds_limit,args.cache_max,args.export_only,args.progress_every)
if __name__=='__main__':main()
