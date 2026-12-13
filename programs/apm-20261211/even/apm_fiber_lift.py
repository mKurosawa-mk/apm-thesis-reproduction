#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Seed-local, NONPERIODIC bounded-lift finder for mod-q projected kernel words.

Let q divide 96, F_q fold each 96-cell by parity, and B_q F_q=F_q B.
For an exact projected kernel u of weight 2/4, enumerate base physical
representatives with exactly one nonzero cell in each selected q-fiber.
Then optionally add 1 or 2 *even* correction pairs within q-fibers.
The lift p has F_q p=u and (only if direct ORIGINAL matrix check passes)
B p=0. This is a sound *subset* of all physical kernels of weight<=8.

No claims about inexistence can be inferred from a missing lift or a cap;
no negative distance claim without an additional proved stabilizer no-go.
"""
from __future__ import annotations
import collections
import itertools
import time
import apm_d14_condition_solver as S
import apm_projected_lift as OLD

VERSION='APM_FIBER_LIFT_v6'


def fiber_pairs(original_cols, *, mod, period=96, blocks=12):
    """All support-weight-2 corrections in ker(F_q), indexed by full syndrome."""
    if period % mod or len(original_cols)!=blocks*period:
        raise ValueError('Fiber matrix mismatch')
    repeat=period//mod
    pairs=collections.defaultdict(list)
    for block in range(blocks):
        for t in range(mod):
            positions=[block*period+t+k*mod for k in range(repeat)]
            for i,j in itertools.combinations(positions,2):
                syn=original_cols[i]^original_cols[j]
                pairs[syn].append((1<<i)|(1<<j))
    return pairs


def representative_bases(qword, *, mod, period=96):
    """All minimal-weight physical p satisfying F_q(p)=qword."""
    repeat=period//mod
    slots=list(S.bit_positions(qword))
    for choice in itertools.product(range(repeat),repeat=len(slots)):
        positions=[(idx//mod)*period+(idx%mod)+k*mod for idx,k in zip(slots,choice)]
        p=sum(1<<j for j in positions)
        yield p,positions


def lift_projected_words(original_cols, qwords, *, mod,
                         max_base_weight=8, correction_pairs=1,
                         max_bases=100000, max_lifts=2000):
    """Find genuinely verified nonperiodic physical kernels for qword subset.

    Enumerates all minimal representatives and <=correction_pairs (0/1/2)
    additional even-fiber pairs, subject to max_bases and max_lifts caps.
    When correction_pairs=2, the two pairs are found using a syndrome lookup
    (not 2^(physical_n) brute force). All candidates are directly verified.
    """
    if mod not in (24,32,48) or 96%mod:
        raise ValueError('Only supported q | 96 with nontrivial fibers: 24,32,48')
    if correction_pairs not in (0,1,2) or max_base_weight not in range(2,13):
        raise ValueError('Invalid correction budget or physical weight')
    if max_bases<=0 or max_lifts<=0:raise ValueError('Caps must be positive')
    if len(original_cols)!=1152:raise ValueError('Expected 12 blocks * 96 columns')
    projected=OLD.projected_matrix(original_cols,mod=mod)
    by_syn=fiber_pairs(original_cols,mod=mod) if correction_pairs else {}
    pairs_flat=[(m,syn) for syn,masks in by_syn.items() for m in masks]
    # One qword can occur from multiple source enumerations, so deduplicate.
    qwords=sorted(set(int(v) for v in qwords),key=lambda v:(v.bit_count(),v))
    good={};nbase=0;checked=0;truncated=False
    for qword in qwords:
        if qword==0 or qword.bit_count()>max_base_weight:continue
        if S.matvec(projected,qword):
            raise ValueError('Input is not a projected kernel')
        for base,positions in representative_bases(qword,mod=mod):
            if nbase>=max_bases or len(good)>=max_lifts:
                truncated=True
                break
            nbase+=1
            base_syn=0
            for j in positions:base_syn^=original_cols[j]
            candidates=[]
            if base_syn==0:candidates.append(base)
            if correction_pairs>=1 and qword.bit_count()+2<=max_base_weight:
                candidates.extend(base^pair for pair in by_syn.get(base_syn,()))
            if correction_pairs>=2 and qword.bit_count()+4<=max_base_weight:
                # Each term c1,c2 folds to zero; their xor also folds to zero.
                # Meet in middle: syn(c2)=syn(base)^syn(c1).
                for pair1,syn1 in pairs_flat:
                    for pair2 in by_syn.get(base_syn^syn1,()):
                        candidates.append(base^pair1^pair2)
                        # Avoid pathologically large degenerate CSS models.
                        if len(candidates)>max_lifts*100:
                            truncated=True;break
                    if truncated:break
            for p in candidates:
                checked+=1
                if p==0 or p.bit_count()>max_base_weight:continue
                if OLD.fold_mask(p,period=96,mod=mod,blocks=12)!=qword:
                    raise AssertionError('Fiber parity changed')
                if S.matvec(original_cols,p):
                    raise AssertionError('Syndrome-matched fiber lift does not satisfy Bp=0')
                periodic=OLD.periodic_lift(qword,period=96,mod=mod,blocks=12)
                # Only noncanonical lifts are new; periodic already in v5.
                if p!=periodic:
                    good.setdefault(p,{'source_mod':mod, 'projected_support':list(S.bit_positions(qword)),
                                      'weight':p.bit_count(), 'corrections_max':correction_pairs})
                if len(good)>=max_lifts:
                    truncated=True;break
            if truncated:break
        if truncated:break
    stats={'mod':mod,'status':'TRUNCATED' if truncated else 'COMPLETE_FOR_SELECTED_PROJECTED_WORDS',
           'projection_words_given':len(qwords), 'representative_bases_tested':nbase,
           'candidate_lifts_verified':checked,'distinct_nonperiodic_lifts':len(good),
           'correction_pairs':correction_pairs, 'max_physical_weight':max_base_weight,
           'note':'Completeness only within selected projected W2/W4 supports, representative/pair budget, and caps.'}
    return good,stats


def discover_fiber_lifts(model, *, mods=(48,32,24), max_base_weight=8,
                         correction_pairs=1, max_projected_words=2000,
                         max_bases_per_mod=100000,max_lifts_per_mod=2000):
    """Physical verified subset, new for *this* seed, no historical lookups."""
    if model.get('seed_config') is None or tuple(model['seed_config'][v] for v in ('J','L','P'))!=(3,12,192):
        raise ValueError('J3 L12 P192 only')
    if model['n']!=1152 or model['m']!=288:raise ValueError('Unexpected geometry')
    t0=time.monotonic();words={'X':{},'Z':{}};details=[]
    for mod in mods:
        for side in ('X','Z'):
            opp='Z' if side=='X' else 'X';original=model['colsB'][opp]
            projected=OLD.projected_matrix(original,mod=mod)
            qwords,cat_trunc=OLD.projected_even_kernels(projected,max_weight=4,
                                                          max_kernels=max_projected_words)
            new,summary=lift_projected_words(original,qwords,mod=mod,
                           max_base_weight=max_base_weight,correction_pairs=correction_pairs,
                           max_bases=max_bases_per_mod,max_lifts=max_lifts_per_mod)
            summary.update(side=side,projected_catalog_truncated=cat_trunc)
            details.append(summary)
            for p,v in new.items():
                words[side].setdefault(p,[]).append(v)
    result={'version':VERSION,'status':'VERIFIED_NONPERIODIC_LIFTS_ONLY_NO_DISTANCE_CLAIM',
         'projection_catalogs':details,
         'base_kernel_lifts':{side:[{'support':list(S.bit_positions(p)),'weight':p.bit_count(),
                                    'sources':values} for p,values in sorted(words[side].items(),
                                                      key=lambda kv:(kv[0].bit_count(),kv[0]))]
                              for side in ('X','Z')},
         'lift_counts':{side:{f'W{w}':sum(p.bit_count()==w for p in words[side])
                                for w in (2,4,6,8)} for side in ('X','Z')},
         'elapsed_seconds':round(time.monotonic()-t0,3),
         'limitations':['Incomplete subset: only projected weight2/4, minimal reps plus bounded same-fiber even corrections.',
                        'No seed-impossibility claim from projection alone.',
                        'W8 physical kernel is not itself a doubled logical of weight<=12.',
                        'All detected physical witnesses directly verified at original P/2=96.']}
    return result,{side:set(words[side]) for side in ('X','Z')}
