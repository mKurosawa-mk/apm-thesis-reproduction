#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Exact structural acceleration for rooted GF(2) circuits.

The accelerated branch pruning has two *necessary* conditions for every
completion of a circuit of weight <= w:
(1) In a group receiving at most one incidence per column, each check touched
    in the partial support has positive EVEN degree in the completed kernel,
    so at most floor(w/2) different checks may have been touched.
(2) At <=2 columns remaining, the missing syndrome must be the XOR of either
    one allowed column, or a pair of allowed columns. The pair is recovered
    exactly by a syndrome-to-column hash table, not searched approximately.

No prior results are used. Works on freshly constructed input columns; resumes
native `apm_kernel_catalog` checkpoints, and retains old signed root artifacts.
"""
from __future__ import annotations
import collections
import time
import apm_kernel_catalog as K
import apm_d14_condition_solver as S

VERSION='STRUCTURAL_A_TOPOLOGY_EXACT_PAIR_CLOSURE_V1'


def enumerate_circuits_root_structural(cols, checks, root, max_weight, group_masks=(),
                                       node_limit=0, seconds_limit=0,
                                       cache_max=100000, progress=None):
    n=len(cols)
    start=time.monotonic()
    node_count=0
    counters=collections.Counter()
    if progress:
        # Existing 3-element DFS frames are converted in place. New checkpoints
        # may have a cached union-of-touched-checks as a fourth frame element.
        stack=[]
        for item in progress['stack']:
            selected=tuple(item[0])
            touched=int(item[3]) if len(item)>3 and item[3] is not None else None
            stack.append((selected,int(item[1]),tuple(item[2]),touched))
        found={tuple(s) for s in progress['found']}
        seen=set(int(v) for v in progress.get('seen',[]))
        total=int(progress.get('nodes_total',0))
    else:
        stack=[((root,),cols[root],(cols[root],) if cols[root] else (),cols[root])]
        found=set();seen=set();total=0

    # Constructed from this run's current input columns; absolutely no support
    # catalog or seed-dependent precomputed data is loaded.
    value_indices=collections.defaultdict(list)
    for j in range(root+1,n):
        value_indices[cols[j]].append(j)
    limit_check_count=max_weight//2
    def too_many_touched(touched):
        return any((touched&g).bit_count()>limit_check_count for g in group_masks)

    while stack:
        if node_limit and node_count>=node_limit:break
        if seconds_limit and (node_count&4095)==0 and time.monotonic()-start>=seconds_limit:break
        sel,syn,pivots,touched=stack.pop()
        if touched is None:
            touched=0
            for j in sel:touched|=cols[j]
        node_count+=1;total+=1
        if syn==0:
            found.add(tuple(sorted(sel)))
            continue
        remaining=max_weight-len(sel)
        if remaining<=0:continue
        selected_bits=sum(1<<j for j in sel)
        if cache_max:
            if selected_bits in seen:continue
            if len(seen)<cache_max:seen.add(selected_bits)
        if group_masks:
            if too_many_touched(touched):
                counters['vertex_budget_pruned']+=1
                continue
            if any((syn&g).bit_count()>remaining for g in group_masks):
                counters['odd_check_budget_pruned']+=1
                continue
        # The branching check is chosen *exactly* as in the original DFS.
        # Any completing support must include at least one still-available
        # column touching one of the current odd checks.
        best=None
        for check in S.bit_positions(syn):
            choices=[j for j in checks[check] if j>root and not ((selected_bits>>j)&1)]
            if not choices:
                best=[];break
            if best is None or len(choices)<len(best):
                best=choices
                if len(best)==1:break
        if not best:continue
        if remaining<=2:
            # Exact terminal algebraic completion, allowing a single terminal
            # column even when two slots are available (<=w, not exactly w).
            for j in best:
                if syn==cols[j]:
                    found.add(tuple(sorted((*sel,j))))
                    counters['one_column_completions']+=1
                if remaining!=2:continue
                # Every minimal dependent full set has independent proper
                # subsets. If S+j is dependent already, S+j+k cannot be a
                # circuit irrespective of k.
                if K.reduce_basis(cols[j],pivots)==0:continue
                for k in value_indices.get(syn^cols[j],()):
                    if k==j or ((selected_bits>>k)&1):continue
                    # One of j,k must touch the chosen odd check, which is
                    # why scanning j only among 'best' loses no pairs.
                    found.add(tuple(sorted((*sel,j,k))))
                    counters['two_column_completions']+=1
            continue
        for j in reversed(best):
            updated_touched=touched|cols[j]
            if group_masks and too_many_touched(updated_touched):
                counters['vertex_budget_pruned']+=1
                continue
            reduced=K.reduce_basis(cols[j],pivots)
            if not reduced:
                if syn==cols[j]:
                    found.add(tuple(sorted((*sel,j))))
                continue
            stack.append((sel+(j,),syn^cols[j],K.insert_basis(reduced,pivots),updated_touched))

    complete=not stack
    answer={'complete':complete,'nodes':node_count,'nodes_total':total,
            'seconds':round(time.monotonic()-start,3),
            'supports':[list(s) for s in sorted(found,key=lambda x:(len(x),x))],
            'acceleration':VERSION,
            'acceleration_stats':dict(counters)}
    if not complete:
        answer['cutoff']='node limit' if node_limit and node_count>=node_limit else 'time limit'
        answer['progress']={'stack':[[list(s),x,list(b),t] for s,x,b,t in stack],
                            'found':answer['supports'],'seen':list(seen),
                            'nodes_total':total}
    return answer
