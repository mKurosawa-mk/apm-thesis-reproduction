#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Verified translation-symmetry reduction for the complete rooted base catalog.

Only the *mathematically proven* root-orbit redundancy is removed. For each
check-matrix side, certify an actual column/check graph automorphism from the
fresh input matrix. A circuit with least block b always has a translation
whose least column lies among the first `period` coordinates of block b.
Thus enumerating these canonical roots and translating their circuits is
complete. Never export a positive distance result before all canonical roots
are complete and every induced root artifact is verified.
"""
from __future__ import annotations
import concurrent.futures, json, pathlib
import apm_kernel_catalog as K
import apm_d14_condition_solver as S
from apm_orbit_spool import OrbitSpool

VERSION = 'APM_BASE_W12_VERIFIED_TRANSLATION_ORBITS_V1'


def row_coordinate(cols, col, group, h):
    val = cols[col] >> (group * h) & ((1 << h) - 1)
    if val.bit_count() != 1:
        raise ValueError('Expected one check per row group (APM affine permutation)')
    return val.bit_length() - 1


def certified_translation(model, cases):
    """Find smallest positive shift shared by X/Z. Test every column edge."""
    spec = model.get('seed_config')
    if spec is None:
        raise ValueError('Verified translation acceleration requires APM seed_config')
    h=int(spec['P'])//2; J=int(spec['J']); L=int(spec['L'])
    if h <= 0 or model['n'] != L*h or model['m'] != J*h:
        raise ValueError('Invalid APM block dimensions')
    coords={}
    for side in ('X','Z'):
        cols=cases[side]['cols']
        coords[side]=[[[row_coordinate(cols,b*h+x,r,h) for x in range(h)]
                       for b in range(L)] for r in range(J)]
    for period in range(1,h+1):
        if h%period:continue
        shifts={};valid=True
        for side in ('X','Z'):
            table=coords[side]
            delta=[(table[r][0][period%h]-table[r][0][0])%h for r in range(J)]
            if not all((table[r][b][(x+period)%h]-table[r][b][x])%h==delta[r]
                       for r in range(J) for b in range(L) for x in range(h)):
                valid=False;break
            # Explicitly verify all iterated translations, not only one step.
            order=h//period
            if any((order*d)%h for d in delta):
                valid=False;break
            shifts[side]=delta
        if valid:
            return {'period':period,'order':h//period,'h':h,'J':J,'L':L,
                    'check_shifts':shifts,
                    'verified_all_edges':True,
                    'case_hashes':{s:cases[s]['hash'] for s in ('X','Z')}}
    raise AssertionError('Identity shift must always be valid')


def translated_support(support, h, period, step):
    return tuple(sorted((j//h)*h+((j%h+period*step)%h) for j in support))


def canonical_roots(block,h,period):
    return range(block*h,block*h+period)


def block_can_close(out,side,block,case,w,sym):
    """All canonical roots complete: transform their *complete* circuit sets."""
    out=pathlib.Path(out);h=sym['h'];period=sym['period'];order=sym['order']
    canonical=canonical_roots(block,h,period)
    if not all(K.rooted_path(out,side,r).is_file() for r in canonical):return False
    with OrbitSpool(out,len(case['cols'])) as spool:
        for root in canonical:
            doc=K.verify_entry(K.rooted_path(out,side,root),side,root,case,w)
            for supp in doc['supports']:
                for step in range(order):
                    spool.add(translated_support(supp,h,period,step))
            del doc
        # Check every independent canonical root before publishing any derived one.
        for root in canonical:
            doc=K.verify_entry(K.rooted_path(out,side,root),side,root,case,w)
            if not spool.matches(root,doc['supports']):
                raise ValueError(f'Symmetry/root catalog disagreement {side}:{root}')
            del doc
        for root in range(block*h,(block+1)*h):
            if root in canonical:continue
            existing=K.rooted_path(out,side,root)
            if existing.is_file():
                check=K.verify_entry(existing,side,root,case,w)
                if not spool.matches(root,check['supports']):
                    raise ValueError(f'Preexisting noncanonical root conflicts with symmetry {side}:{root}')
                del check
                continue
            keys=spool.keys(root)
            # Fixed-width big-endian indices preserve tuple lexicographic order.
            doc={'complete':True,'nodes':0,'nodes_total':0,'seconds':0.0,
                 'supports':[list(spool.decode(v)) for v in sorted(keys,key=lambda x:(len(x),x))],
                 'side':side,'root':root,'w':w,'version':K.VERSION,
                 'domain_sha256':case['hash'],
                 'symmetry_provenance':{'version':VERSION,'block':block,'period':period,
                                       'order':order,'domain_sha256':case['hash']}}
            del keys
            doc['self_sha256']=K.packed_sha(doc)
            K.atomic_json(existing,doc)
            del doc
            K.verify_entry(existing,side,root,case,w)
            K.progress_path(out,side,root).unlink(missing_ok=True)
    return True


def run(data,out,*,w=12,workers=1,start_root=None,root_count=0,
        node_limit=0,seconds_limit=0,cache_max=100000,progress_every=25,structural_a=False,
        max_composed_words=None):
    model=S.parse_model(data);n=model['n']
    if w not in (12,14,16,18):raise ValueError('Orbit extension supports W12/W14/W16/W18')
    out=pathlib.Path(out);cases=K.cases_for_model(model)
    sym=certified_translation(model,cases)
    K.atomic_json(out/'APM_TRANSLATION_SYMMETRY.json',{'version':VERSION,**sym})
    print(f'SYMMETRY_VERIFIED=YES PERIOD={sym["period"]} ORDER={sym["order"]} '
          f'CANONICAL_ROOTS_PER_SIDE={sym["L"]*sym["period"]}/{n}',flush=True)
    # Close any earlier finished canonical blocks, including ones from older runs.
    for side in ('X','Z'):
        for b in range(sym['L']):block_can_close(out,side,b,cases[side],w,sym)
    representatives=[b*sym['h']+i for b in range(sym['L']) for i in range(sym['period'])]
    candidates=[r for r in representatives if start_root is None or r>=start_root]
    if root_count:
        # An explicit start_root selects a canonical interval in increasing order.
        # Without a start, select only the next `root_count` missing representative
        # roots, so calls advance across blocks and reuse earlier checkpoints.
        if start_root is None:
            candidates=[r for r in candidates if not all(K.rooted_path(out,s,r).exists() for s in ('X','Z'))]
        candidates=candidates[:root_count]
    queued=[]
    for side in ('X','Z'):
        for root in candidates:
            p=K.rooted_path(out,side,root)
            if p.is_file():K.verify_entry(p,side,root,cases[side],w)
            else:queued.append((side,root,w,node_limit,seconds_limit,cache_max,str(out),structural_a))
    if structural_a:print('STRUCTURAL_A=TOUCHED_CHECK_VERTEX_BUDGET+EXACT_PAIR_CLOSURE',flush=True)
    print(f'ROOTS_QUEUED={len(queued)} CANONICAL_TOTAL={len(representatives)*2} '
          f'ORIGINAL_TOTAL={2*n} WORKERS={workers}',flush=True)
    if queued:
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers,initializer=K.init_worker,initargs=(cases,)) as executor:
            jobs={executor.submit(K.run_root,j):(j[0],j[1]) for j in queued}
            for i,future in enumerate(concurrent.futures.as_completed(jobs),1):
                side,root=jobs[future];ans=future.result()
                if i<=5 or i%max(1,progress_every)==0:
                    print(f'ROOT={side}:{root} status={"COMPLETE" if ans["complete"] else "INCOMPLETE"} '
                          f'nodes={ans["nodes"]} cumulative={ans["nodes_total"]} '
                          f'PROGRESS={i}/{len(queued)}',flush=True)
    closed={'X':0,'Z':0}
    for side in ('X','Z'):
        for b in range(sym['L']):
            if block_can_close(out,side,b,cases[side],w,sym):closed[side]+=1
    print('SYMMETRY_CLOSED_BLOCKS='+json.dumps(closed),flush=True)
    # Delegate the final catalog construction and *every-root verification* to
    # the existing verified kernel engine; no queued DFS work here.
    report=K.run(data,out,w=w,workers=1,start_root=n,root_count=0,export_only=True,
                 max_composed_words=max_composed_words)
    report['symmetry_verified']=sym
    report['symmetry_closed_blocks']=closed
    K.atomic_json(out/'APM_KERNEL_CATALOG_REPORT.json',report)
    return report
