#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Exact mod-(P/2) weight-8 BASE kernel from three-colour affine parity.

IMPORTANT: a base weight-8 word doubles to physical weight 16, ABOVE the
weight-12 exclusion window for d>=14. Its existence, quotient rank and
capacity CANNOT be used alone as a d<14 no-go certificate.

The input seed defines a triple of affine check coordinates per column.
For each root, the existing verified circuit enumerator branches on an odd
check-row parity congruence, exhaustively producing minimal zero-syndrome
sets through weight 8. Every nonminimal W8 support is a disjoint union of
kernel supports of weights 2+6 or 4+4. Exact lower-weight catalogs are
recomputed from input coefficients, never imported from an old seed.

Root checkpoints are confined to the current input-hash-locked run directory
and verified against the freshly rebuilt B_X/B_Z matrices before being used.
A partial root run is UNDECIDED, not evidence of W8 absence.
"""
from __future__ import annotations
import gzip, hashlib, json, pathlib, tempfile, os, collections
import apm_algebraic_w2w4 as L
import apm_algebraic_w6 as W6
import apm_kernel_catalog as K
import apm_d14_condition_solver as S

VERSION = 'APM_ALGEBRAIC_BASE_W8_V3_20261103'

class ResourceLimit(L.ResourceLimit):
    pass


def compose_exact_w8(w8_circuits, low_words, *, max_words=250000,
                     max_joins=4000000):
    """Exhaustive W8, via circuits + disjoint (W2,W6) or (W4,W4).

    All input words must be exact kernel supports; there are no extra
    dependencies on cycle-free girth or on an assumed topology atlas.
    """
    w2=set(v for v in low_words if v.bit_count()==2)
    w4=sorted(set(v for v in low_words if v.bit_count()==4))
    w6=set(v for v in low_words if v.bit_count()==6)
    result=set(w8_circuits)
    if any(x.bit_count()!=8 for x in result):
        raise ValueError('weight-eight circuit list has a non-W8 element')
    if max_words and len(result)>max_words:
        raise ResourceLimit('W8 circuit count exceeds word cap')
    joins=0
    for a in w2:
        for b in w6:
            joins+=1
            if max_joins and joins>max_joins:
                raise ResourceLimit('W8 (W2,W6) join budget exceeded')
            if not(a&b):
                result.add(a|b)
                if max_words and len(result)>max_words:
                    raise ResourceLimit('W8 composed word budget exceeded')
    for i,a in enumerate(w4):
        for b in w4[i+1:]:
            joins+=1
            if max_joins and joins>max_joins:
                raise ResourceLimit('W8 (W4,W4) join budget exceeded')
            if not(a&b):
                result.add(a|b)
                if max_words and len(result)>max_words:
                    raise ResourceLimit('W8 composed word budget exceeded')
    return sorted(result), {'circuit_count_w8':len(set(w8_circuits)),
                            'join_cases':joins,
                            'w2_count':len(w2), 'w4_count':len(w4), 'w6_count':len(w6)}


def collect_w8_circuits(model, out_dir):
    """Verify every completed root against the *current* seed matrices."""
    cases=K.cases_for_model(model)
    n=model['n']; results={};counts={}
    for side in ('X','Z'):
        words=set();done=0
        for root in range(n):
            path=K.rooted_path(out_dir,side,root)
            if not path.is_file():continue
            doc=K.verify_entry(path,side,root,cases[side],8)
            done+=1
            for seq in doc['supports']:
                if len(seq)==8:
                    v=sum(1<<j for j in seq)
                    if v in words:raise ValueError('duplicate W8 circuit across roots')
                    words.add(v)
        counts[side]=done
        results[side]=sorted(words) if done==n else None
    return counts,results


def _publish_archive(path,content):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('wb',delete=False,dir=path.parent,prefix='.apm-w8-') as f:
        temp=pathlib.Path(f.name)
        with gzip.GzipFile(fileobj=f,mode='wb',compresslevel=6) as z:
            z.write(json.dumps(content,separators=(',',':'),sort_keys=True).encode('utf8'))
    os.replace(temp,path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_report(g,P,config,model,out,*,workers=4,start_root=None,root_count=0,
               seconds_limit=3.0,node_limit=0,progress_every=30,
               max_pairs=3500000,max_words=250000,
               max_partner_triplets=5000000,max_joins=4000000):
    """One seed and one P; complete only with every X/Z root finished."""
    out=pathlib.Path(out)
    if model['n'] != 12*(P//2) or model['m'] != 3*(P//2) or P%2:
        raise ValueError('W8 requires an even half lift of the 3x12 APM base')
    # Truly independent coefficient/column consistency before branch generation.
    q=P//2
    for side in ('X','Z'):
        opp='Z' if side=='X' else 'X'
        labels=L.check_coordinates(g,q,opp)
        if any(sum(1<<(r*q+val) for r,val in enumerate(t))!=c
               for t,c in zip(labels,model['colsB'][opp])):
            raise ValueError('W8 input seed coefficient orientation mismatch')
        if len(labels)!=model['n']:
            raise ValueError('W8 column count mismatch')
    root_dir=out/'w8_base_kernel'
    if start_root is None:
        start_root=0
        if root_count:
            for r in range(model['n']):
                if any(not K.rooted_path(root_dir,side,r).is_file() for side in ('X','Z')):
                    start_root=r;break
    root_stat=K.run(config,root_dir,w=8,workers=workers,start_root=start_root,
                    root_count=root_count,node_limit=node_limit,
                    seconds_limit=seconds_limit,progress_every=progress_every)
    counts,circuits=collect_w8_circuits(model,root_dir)
    base={'generator':VERSION, 'status':'UNDECIDED_W8_ROOTS_INCOMPLETE',
          'basis_catalog_complete_through_weight':6,
          'root_counts':counts,'roots_expected_per_side':model['n'],
          'last_root_window_start':start_root,
          'proof_scope':'mod-P/2 base W8 only; no physical d>=14 conclusion',
          'physical_weight_of_doubled_W8':16,
          'upper_bound_d':None,
          'limitations':['W8 base quotient/capacity is NOT a d>=14 no-go for physical weight<=12',
                         'Non-doubled physical W8/W10/W12 and base W10/W12 remain unexamined',
                         'W8 exhaustive rooted parity enumeration is not a closed-form seed selection rule']}
    if any(counts[s]!=model['n'] for s in ('X','Z')):
        return base
    # Fresh LOWER W2/W4/W6: no external old catalog or seed-specific data.
    lower24,words24=L.run(g,P,model,max_pairs=max_pairs,max_words=max_words)
    lower6,words6=W6.run(g,P,model,max_pairs=max_pairs,max_words=max_words,
                          max_partner_triplets=max_partner_triplets)
    records={};full={}
    for side in ('X','Z'):
        low=words24[side]+words6[side]
        # Cross-check short circuits from independent matrix root engine against
        # exact coefficient-derived parity catalogs. Every circuit must be present.
        case=K.cases_for_model(model)[side]
        lowers=set(low)
        for root in range(model['n']):
            doc=K.verify_entry(K.rooted_path(root_dir,side,root),side,root,case,8)
            for seq in doc['supports']:
                if len(seq)<8 and sum(1<<j for j in seq) not in lowers:
                    raise ValueError('W8 rooted lower circuit absent from exact W2/W4/W6 congruences')
        words,stats=compose_exact_w8(circuits[side],low,max_words=max_words,max_joins=max_joins)
        opposite='Z' if side=='X' else 'X'
        if any(S.matvec(model['colsB'][opposite],v)!=0 for v in words):
            raise ValueError('independent W8 syndrome check failed')
        # Rank is DIAGNOSTIC ONLY; never a d>=14 impossibility at W8.
        rank8=L.quotient_rank(words,model['B'+side])
        rankle8=L.quotient_rank(low+words,model['B'+side])
        capacity=model['m']-len(S.row_basis(model['B'+side]))
        records[side]={'W8_count':len(words),'W8_quotient_rank':rank8,
                       'quotient_rank_le8':rankle8,
                       'absorption_capacity':capacity,
                       'general_upper_bound_d_from_doubled_W8':16 if rank8>capacity else None,
                       'w8_capacity_no_go_for_target_d14':False,
                       'catalog_complete_weight8':True,**stats}
        full[side]=words
    archive=out/'algebraic_w8_supports.json.gz'
    content={'version':VERSION,'P':P,'base_modulus':q,
             'seed_sha256':K.packed_sha(g),
             'supports':{side:[[ *S.bit_positions(v)] for v in full[side]]
                         for side in ('X','Z')}}
    sha=_publish_archive(archive,content)
    return {**base,'status':'NOT_EXCLUDED_BY_W2W4W6W8',
            'basis_catalog_complete_through_weight':8,
            'records':records,'support_archive':archive.name,
            'support_archive_sha256':sha,'seed_sha256':K.packed_sha(g),
            'provenance':'Fresh coefficient-derived complete base W2/W4/W6 plus rooted affine-parity W8 circuits and disjoint union; all roots verified',
            'note':'Exact base W8 complete but no new d>=14 no-go is asserted'}
