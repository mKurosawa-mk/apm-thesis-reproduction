#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent exhaustive reference and original-DFS comparison for structural A."""
import itertools,json,pathlib,random,tempfile
import apm_kernel_catalog as K
import apm_d14_condition_solver as S
from apm_structural_a import enumerate_circuits_root_structural as F
import apm_construct as A


def supports(r):return set(map(tuple,r['supports']))


def independent(mat):return len(S.row_basis(mat))==len(mat)


def brute_circuits(cols,w):
    res=set();n=len(cols)
    for d in range(1,min(w,n)+1):
        for comb in itertools.combinations(range(n),d):
            v=0
            for j in comb:v^=cols[j]
            if v:continue
            if independent([cols[j] for j in comb[:-1]]):res.add(comb)
    return res


def trial_random(seed):
    rng=random.Random(seed)
    J=rng.choice([2,3]); h=rng.choice([3,4,5]); L=rng.choice([2,3]);n=h*L;m=J*h
    cols=[]
    for i in range(n):
        v=0
        for r in range(J):v|=1<<(r*h+rng.randrange(h))
        cols.append(v)
    masks=[((1<<h)-1)<<(r*h) for r in range(J)]
    checks=K.incidence(cols,m);w=rng.randrange(3, min(n,12)+1)
    expected=brute_circuits(cols,w)
    actual=set()
    for root in range(n):
        old=K.enumerate_circuits_root(cols,checks,root,w,masks)
        new=F(cols,checks,root,w,masks)
        assert old['complete'] and new['complete'],(seed,root)
        assert supports(old)==supports(new),(seed,root,'baseline mismatch',supports(old)^supports(new))
        actual|=supports(new)
    assert actual==expected,(seed,'brute mismatch',actual^expected)


def trial_resume(seed):
    rng=random.Random(seed);J=3;h=5;L=3;n=h*L;m=J*h
    cols=[sum(1<<(r*h+rng.randrange(h)) for r in range(J)) for _ in range(n)]
    checks=K.incidence(cols,m);groups=[((1<<h)-1)<<(r*h) for r in range(J)]
    for root in range(min(5,n)):
        reference=K.enumerate_circuits_root(cols,checks,root,12,groups)
        current=K.enumerate_circuits_root(cols,checks,root,12,groups,node_limit=8)
        if current['complete']:
            assert supports(current)==supports(reference)
            continue
        steps=0
        while not current['complete']:
            current=F(cols,checks,root,12,groups,node_limit=11,progress=current['progress'])
            steps+=1
            assert steps<400,(seed,root,steps)
        assert supports(current)==supports(reference),(seed,root,'resume mismatch')


def trial_real():
    data=json.loads(pathlib.Path(__file__).with_name('known_d14_reachable_family.json').read_text())
    P,g,dirs,family,conf=A.make_spec(data)
    model=S.parse_model(conf)
    cases=K.cases_for_model(model)
    for side in 'XZ':
        case=cases[side]
        for root in (1056,960,864,576,480):
            limit=1000000 if root in (576,480) else 5000
            old=K.enumerate_circuits_root(case['cols'],case['checks'],root,12,case['groups'],node_limit=limit)
            new=F(case['cols'],case['checks'],root,12,case['groups'],node_limit=limit)
            assert old['complete'] and new['complete'],(side,root)
            assert supports(old)==supports(new),(side,root,'real mismatch')
    return model,cases


def main():
    for seed in range(60):trial_random(seed)
    print('PASS_STR_A_RANDOM brute force+baseline 60 sparse 2/3-group models')
    for seed in range(15):trial_resume(seed)
    print('PASS_STR_A_RESUME native 3-field checkpoints -> fast 4-field checkpoints exact')
    trial_real()
    print('PASS_STR_A_P192 baseline vs structural exact circuits (X/Z, 1056/960/864/576/480)')


if __name__=='__main__':main()
