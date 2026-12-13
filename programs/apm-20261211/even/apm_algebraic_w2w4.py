#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Exact coefficient-derived W2/W4 BASE-kernel conditions; no rooted DFS.

For each column (block, x), the three check coordinates are affine functions
of x modulo q=P/2, in the model's actual HX/HZ conventions. Two columns have
a parity signature with, in each row group, either an empty pair (equal check
coordinate) or an unordered pair of distinct check coordinates. A subset of
four distinct columns is in the kernel iff the parity signatures of a partition
into two pairs agree. This is an exact algebraic/congruence enumeration, and
includes nonminimal, disconnected and duplicate-column configurations.

Proof scope: weight EXACTLY 2 and 4 in ker(B_opp) of the fixed mod-(P/2)
base. It is NOT a complete weight <=12 catalog, and does not certify d>=14.
"""
from __future__ import annotations
import collections, hashlib, json, math, pathlib
import apm_d14_condition_solver as S

VERSION='APM_ALGEBRAIC_BASE_W2W4_V1_20261103'


def check_coordinates(g,q,check_side):
    """Per-column triple (check row group coordinate), computed from APM maps."""
    if q<1:raise ValueError('modulus must be >=1')
    if check_side not in ('X','Z'):raise ValueError('check_side must be X or Z')
    out=[]
    for block in range(12):
        t=block%6
        maps=[]
        for r in range(3):
            if check_side=='X':
                idx=(t-r)%6
                k1,k2=('a','b') if block<6 else ('c','d')
                a,b=g[k1][idx]%q,g[k2][idx]%q
                maps.append((a,b))
            else:
                idx=(r-t)%6
                k1,k2=('c','d') if block<6 else ('a','b')
                a,b=g[k1][idx]%q,g[k2][idx]%q
                if math.gcd(a,q)!=1:raise ValueError('non-unit APM multiplier')
                ainv=pow(a,-1,q)
                maps.append((ainv,(-ainv*b)%q))
        for x in range(q):
            out.append(tuple((a*x+b)%q for a,b in maps))
    return out


def parity_pair_code(x,y):
    """Unique code for unordered distinct check pair (x,y), or 0 if equal."""
    if x==y:return 0
    a,b=(x,y) if x<y else (y,x)
    return 1+b*(b-1)//2+a


def pair_signature(u,v,radix):
    """Canonical 3-colour parity syndrome of two columns, encoded as int."""
    return (parity_pair_code(u[0],v[0]) + radix*parity_pair_code(u[1],v[1])
            + radix*radix*parity_pair_code(u[2],v[2]))


def enumerate_w2w4_from_labels(labels,q,max_pairs=3500000,max_words=250000,*,on_word=None,_index_out=None):
    """Enumerate ALL nonzero kernel words of weights 2 and 4.

    Raises ResourceLimit if proof completeness is not possible under limits;
    callers MUST treat such outcomes as undecided, never as absence of words.
    """
    n=len(labels);pair_count=n*(n-1)//2
    if max_pairs and pair_count>max_pairs:
        raise ResourceLimit(f'pair budget {pair_count}>{max_pairs}')
    if n==0 or any(len(t)!=3 or any(not 0<=c<q for c in t) for t in labels):
        raise ValueError('invalid column coordinate profile')
    radix=1+q*(q-1)//2
    # signature -> packed pair id i*n+j, or list once collisions occur.
    buckets={};w2=set();w4=set();collisions=0
    for i,u in enumerate(labels):
        for j in range(i+1,n):
            sig=pair_signature(u,labels[j],radix)
            packed=i*n+j
            if sig==0:
                p=(1<<i)|(1<<j)
                w2.add(p)
                if max_words and len(w2)+len(w4)>max_words:
                    raise ResourceLimit('W2/W4 support count exceeds limit')
                if on_word is not None:on_word(p)
            prev=buckets.get(sig)
            if prev is None:
                buckets[sig]=packed
                continue
            if isinstance(prev,int):
                earlier=(prev,)
                buckets[sig]=[prev,packed]
            else:
                earlier=prev
                prev.append(packed)
            for old in earlier:
                k,l=divmod(old,n)
                if i==k or i==l or j==k or j==l:continue
                collisions+=1
                p=(1<<i)|(1<<j)|(1<<k)|(1<<l)
                new=p not in w4
                w4.add(p)
                if max_words and len(w2)+len(w4)>max_words:
                    raise ResourceLimit('W2/W4 support count exceeds limit')
                if new and on_word is not None:on_word(p)
    if _index_out is not None:
        # Publish only AFTER the complete pair loop, never a prefix.
        _index_out.append((q,tuple(labels),buckets,w2,w4))
    return {'W2':sorted(w2),'W4':sorted(w4),
            'pair_count':pair_count,'distinct_pair_signatures':len(buckets),
            'disjoint_pair_collisions':collisions}


class ResourceLimit(RuntimeError):pass


def quotient_rank(words,own_rows):
    """Dimension of image of a low-weight kernel span in ker(B_opp)/Row B_M."""
    rb=S.row_basis(own_rows)
    independent=S.row_basis(S.reduce(v,rb) for v in words)
    return len(independent)


def run(g,P,model,*,max_pairs=3500000,max_words=250000,on_word=None,_indexes=None):
    """Fresh exact base W2/W4 enumeration, both logical sides."""
    if P%2 or model['n']!=12*(P//2) or model['m']!=3*(P//2):
        raise ValueError('This exact W2/W4 generator requires the 3x12 half-lift base')
    q=P//2; result={};words={}
    for side in ('X','Z'):
        opp='Z' if side=='X' else 'X'
        triples=check_coordinates(g,q,opp)
        # Independent consistency guard: compare formula-derived congruence labels
        # with the generator's actual low-modulus B_opp columns.
        for i,(y0,y1,y2) in enumerate(triples):
            expected=(1<<y0)|(1<<(q+y1))|(1<<(2*q+y2))
            if expected!=model['colsB'][opp][i]:
                raise ValueError(f'APM orientation mismatch at {side}:{i}')
        holder=[] if _indexes is not None else None
        cat=enumerate_w2w4_from_labels(triples,q,max_pairs,max_words,
                on_word=None if on_word is None else lambda p:on_word(side,p),_index_out=holder)
        arr=cat['W2']+cat['W4']
        if any(S.matvec(model['colsB'][opp],v)!=0 for v in arr):
            raise ValueError('algebraic support not in base kernel')
        row=model['B'+side]
        q2=quotient_rank(cat['W2'],row)
        q4=quotient_rank(arr,row)
        capacity=model['m']-len(S.row_basis(row))
        result[side]={
            'W2_count':len(cat['W2']),'W4_count':len(cat['W4']),
            'quotient_rank_le2':q2,'quotient_rank_le4':q4,
            'base_rank_own':len(S.row_basis(row)),'absorption_capacity':capacity,
            'pair_count':cat['pair_count'],
            'distinct_pair_signatures':cat['distinct_pair_signatures'],
            'disjoint_pair_collisions':cat['disjoint_pair_collisions']}
        words[side]=arr
        if _indexes is not None:_indexes[side]=holder[0]
    return result,words


def doubled_necessary_conditions(model,words,max_kernel_dim=12,
                                  max_affine_pieces=200000,max_weight=4):
    """Exact necessary avoidance of doubled (p,p), wt(p)<=max_weight, not all logicals.

    For each base p, (p,p) is a logical obstruction unless
    p in Row(B_M) + T_M(z)^T Ker(B_M^T). Intersect the exact affine unions.
    Empty -> sound no-go; nonempty -> only a necessary screen, NOT d>=14.
    """
    s=model['s'];safe=[] if model['css_space'] is None else [model['css_space']]
    stats={'witness_count':0,'affine_loci_count':0,'constraints_processed':0}
    if not safe:return safe,stats
    for side in ('X','Z'):
        own=S.row_basis(model['B'+side])
        K=S.pow2_span(S.dependencies(model['B'+side]),max_kernel_dim)
        t0=model['T'+side+'0'];td=model['T'+side+'d']
        for p in words[side]:
            if p.bit_count()>max_weight:continue
            keep=[]
            for k in K:
                b=S.reduce(p ^ S.rowsum(t0,k),own)
                effects=[S.reduce(S.rowsum(t,k),own) for t in td]
                aff=S.locus_for_vector(b,effects,0,s)
                if aff is not None:keep.append(aff)
            keep=S.uniq_spaces(keep)
            stats['witness_count']+=1
            stats['affine_loci_count']+=len(keep)
            safe=S.intersect_union(safe,keep)
            stats['constraints_processed']+=1
            if len(safe)>max_affine_pieces:
                raise ResourceLimit('affine partition count exceeds limit')
            if not safe:return safe,stats
    return safe,stats


def independent_quotient_witnesses(words, own_rows, count):
    """Small independent supporting set, for a checkable capacity certificate."""
    rb=S.row_basis(own_rows)
    pivots={};selected=[]
    for p in sorted(words,key=lambda v:(v.bit_count(),v)):
        v=S.reduce(p,rb)
        if not v:continue
        v=S.reduce(v,pivots)
        if v:
            pivots[v.bit_length()-1]=v
            selected.append([*S.bit_positions(p)])
            if len(selected)>=count:break
    return selected


def run_report(g,P,model,*,max_pairs=3500000,max_words=250000,
               max_kernel_dim=12, max_affine_pieces=200000, _fresh=None):
    records,words=run(g,P,model,max_pairs=max_pairs,max_words=max_words) if _fresh is None else _fresh
    failures=[side for side in ('X','Z')
              if records[side]['quotient_rank_le4']>records[side]['absorption_capacity']]
    if failures:
        return {
            'status':'NO_GO_CERTIFIED','reason':'ONE_STAGE_WEIGHT4_CAPACITY',
            'side':failures[0],'records':records,
            'proof':'All mod-P/2 weight <=4 logical classes are accounted for by pair-parity congruences.',
            'upper_bound_d':8,'basis_catalog_complete_through_weight':4,
            'independent_quotient_witnesses':independent_quotient_witnesses(
                words[failures[0]],model['B'+failures[0]],records[failures[0]]['absorption_capacity']+1)},words
    try:
        spaces,stats=doubled_necessary_conditions(model,words,max_kernel_dim,max_affine_pieces)
    except RuntimeError as exc:
        # A resource cap is never a proof of distance or no-go.
        return {'status':'UNDECIDED_RESOURCE_LIMIT','reason':str(exc),
                'records':records,'basis_catalog_complete_through_weight':4},words
    return {
        'status':'NO_GO_CERTIFIED' if not spaces else 'NOT_EXCLUDED_BY_W2W4',
        'reason':'DOUBLED_W2W4_AFFINE_CONSTRAINTS_EMPTY' if not spaces else 'W2W4_ONLY_NOT_A_DISTANCE_PROOF',
        'records':records,'doubled_necessary_conditions':stats,
        'affine_safe_pieces':len(spaces),
        'affine_safe_free_dimensions':[p.size_log2() for p in spaces],
        'upper_bound_d':8 if not spaces else None,
        'basis_catalog_complete_through_weight':4,
        'limitations':['This is a necessary filter for d>=14, not a full lowweight condition generator.',
                       'W6/W8/W10/W12 and non-doubled lifts are not addressed.']},words
