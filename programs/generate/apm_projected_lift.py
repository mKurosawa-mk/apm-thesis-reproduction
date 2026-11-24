#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent projected-kernel enumeration + CERTIFIED physical period lifts.

No external seed catalogue, no result lookup. Fixed J=3,L=12,P=192 B geometry.
For q | 96 we build q-period folded B by verifying F_row B = B_q F_col
COLUMN BY COLUMN. Enumerate all projected kernels of wt2/4 (when columns
have odd parity, odd kernel weights are mathematically impossible).

Canonical periodic lift L_q sets all (96/q) positions corresponding to each
q-position. Every candidate is independently tested against ORIGINAL B_opp.
Projected kernels which fail physical verification are discarded, never used.
For physical wt(p)<=6, the doubled logical D(p) has wt<=12 and is passed to
old exact stabilizer-absorption no-go. Physical wt(p)=8 can be used as a
*subset* of the existing W8 symbolic obstruction catalogue; its mere
existence is NOT a no-go witness and no distance conclusion is asserted.
"""
from __future__ import annotations
from collections import defaultdict
import hashlib, json, time
import apm_d14_condition_solver as S

VERSION='APM_PROJECTED_LIFT_v5'


def fold_mask(mask,*,period,mod,blocks):
    if period%mod:raise ValueError('mod must divide period')
    out=0
    for idx in S.bit_positions(mask):
        b,t=divmod(idx,period)
        if b>=blocks:raise ValueError('mask outside original domain')
        out ^=1<<(b*mod+(t%mod))
    return out


def periodic_lift(mask,*,period,mod,blocks):
    if period%mod:raise ValueError('mod must divide period')
    out=0
    for idx in S.bit_positions(mask):
        b,t=divmod(idx,mod)
        if b>=blocks:raise ValueError('mask outside projected domain')
        for offset in range(t,period,mod):
            out |=1<<(b*period+offset)
    return out


def projected_matrix(cols,*,row_period=96,column_period=96,mod=48,
                     row_blocks=3,column_blocks=12):
    """Build q-period folded column checks, verifying period covariance.

    F_row B = B_q F_col, which is a necessary identity to interpret B_q
    as a genuine quotient. No unsupported quotient is silently accepted.
    """
    if len(cols)!=column_period*column_blocks or row_period%mod or column_period%mod:
        raise ValueError('Projection shape is not supported')
    qcols=[]
    for b in range(column_blocks):
        for t in range(mod):
            folded=fold_mask(cols[b*column_period+t],period=row_period,
                             mod=mod,blocks=row_blocks)
            for offset in range(t+mod,column_period,mod):
                other=fold_mask(cols[b*column_period+offset],period=row_period,
                                mod=mod,blocks=row_blocks)
                if other!=folded:
                    raise ValueError(f'Projected B is not period-equivariant, block {b}, t {t}')
            qcols.append(folded)
    return qcols


def projected_even_kernels(cols,*,max_weight=4,max_kernels=20000):
    """Exact even-weight <=4 kernel enumeration, or sound capped subset.

    All columns MUST have odd Hamming weight, so odd-weight kernels cannot
    exist. A cap affects only completeness, never the validity of witnesses.
    """
    if max_weight not in (2,4):raise ValueError('max weight 2 or 4')
    if not all(v.bit_count()&1 for v in cols):
        raise ValueError('Odd-weight column property failed; cannot use even-only catalogue')
    groups={};found=set();truncated=False
    for j,c in enumerate(cols):
        # all pairs (i,j), i<j
        for i in range(j):
            syn=cols[i]^c
            # q-weight2
            if syn==0:
                found.add((1<<i)|(1<<j))
                if len(found)>=max_kernels:
                    return sorted(found),True
            if max_weight>=4:
                old=groups.get(syn)
                if old:
                    for pair in old:
                        a,b=pair
                        if a==i or a==j or b==i or b==j:continue
                        found.add((1<<a)|(1<<b)|(1<<i)|(1<<j))
                        if len(found)>=max_kernels:
                            return sorted(found),True
                    old.append((i,j))
                else:groups[syn]=[(i,j)]
    return sorted(found,key=lambda x:(x.bit_count(),x)),truncated


def discover_lifts(model,*,mods=(48,32,96),max_base_weight=8,
                   max_kernels_per_mod=20000):
    """Find and independently verify lifted kernel words for given seed.

    Every emitted p obeys B_opposite*p=0 and wt(p)<=max_base_weight.
    No input seed's external or historical catalogue is read.
    """
    g=model.get('seed_config')
    if not g or tuple(g[x] for x in ('J','L','P'))!=(3,12,192):
        raise ValueError('Only J=3,L=12,P=192 supported')
    if model['m']!=288 or model['n']!=1152:
        raise ValueError('Unexpected matrix dimensions')
    if not (1<=max_base_weight<=12):raise ValueError('base-weight bound 1..12')
    t0=time.monotonic()
    words={'X':{},'Z':{}}
    details=[]
    for mod in mods:
        if 96%mod:raise ValueError('Unsupported quotient mod')
        for side in ('X','Z'):
            opp='Z' if side=='X' else 'X'
            original=model['colsB'][opp]
            projected=projected_matrix(original,mod=mod)
            repeats=96//mod
            max_pweight=min(4, max_base_weight//repeats)
            # Only even q-weights possible. If no physical lowweight lift,
            # record and safely skip.
            if max_pweight<2:
                details.append({'side':side,'mod':mod,'status':'NO_WEIGHT_BUDGET',
                                'periodic_copies':repeats,'tested_projection_words':0,
                                'verified_lifted_words':0,'catalog_complete_through_quotient_weight':0})
                continue
            max_q_weight=4 if max_pweight>=4 else 2
            candidates,truncated=projected_even_kernels(projected,max_weight=max_q_weight,
                                                         max_kernels=max_kernels_per_mod)
            verified=0
            for qword in candidates:
                p=periodic_lift(qword,period=96,mod=mod,blocks=12)
                if p.bit_count()!=repeats*qword.bit_count() or p.bit_count()>max_base_weight:
                    raise AssertionError('Bad periodic lift weight')
                if S.matvec(original,p)!=0:
                    raise ValueError(f'Quotient kernel did not lift to full kernel, side {side}, mod {mod}')
                # independent projected zero-syndrome check as well
                if S.matvec(projected,qword):raise AssertionError('Projective syndrome mismatch')
                words[side].setdefault(p,[]).append(mod)
                verified+=1
            details.append({'side':side,'mod':mod,'status':'TRUNCATED' if truncated else 'COMPLETE',
                            'periodic_copies':repeats,'max_quotient_weight':max_q_weight,
                            'tested_projection_words':len(candidates),'verified_lifted_words':verified,
                            'catalog_complete_through_quotient_weight':max_q_weight if not truncated else None})
    result={'version':VERSION,
            'status':'VERIFIED_LIFTS_ONLY_NO_DISTANCE_CLAIM',
            'projection_catalogs':details,
            'base_kernel_lifts':{side:[{'support':[i for i in S.bit_positions(p)],
                                         'weight':p.bit_count(),'source_moduli':sorted(mods)}
                                        for p,mods in sorted(words[side].items(),key=lambda kv:(kv[0].bit_count(),kv[0]))]
                                 for side in ('X','Z')},
            'lift_counts':{side:{f'W{w}':sum(p.bit_count()==w for p in words[side])
                                  for w in (2,4,6,8,10,12)} for side in ('X','Z')},
            'elapsed_seconds':round(time.monotonic()-t0,3),
            'limitations':['Not an exhaustive physical kernel catalogue.',
                           'Some quotient types and lifts other than canonical periodic lifts are not enumerated.',
                           'Physical weight-8 kernel alone does not prove a logical of weight <=12.',
                           'No d>=14 positive result follows from this stage.']}
    return result,{s:set(words[s]) for s in ('X','Z')}
