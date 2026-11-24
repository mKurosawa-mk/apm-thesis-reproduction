#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent exact circuit comparison for certified translation closure."""
import json,pathlib,random,tempfile,math
import apm_orbit_catalog as O
import apm_kernel_catalog as K
import apm_d14_condition_solver as S


def make_fake(h,L,J,seed,vary_slopes=False):
    rng=random.Random(seed);cols={}
    # Each color/block affine slope is 1, giving a true shift-by-one automorphism.
    for side in 'XZ':
        beta=[[rng.randrange(h) for _ in range(L)] for _ in range(J)]
        units=[a for a in range(h) if math.gcd(a,h)==1]
        slopes=[[rng.choice(units) if vary_slopes else 1 for _ in range(L)] for _ in range(J)]
        columns=[]
        for b in range(L):
            for x in range(h):
                v=0
                for r in range(J):v|=1<<(r*h+((slopes[r][b]*x+beta[r][b])%h))
                columns.append(v)
        cols[side]=columns
    model={'n':h*L,'m':h*J,'seed_config':{'P':2*h,'J':J,'L':L}}
    cases={side:{'cols':cols[side],'checks':K.incidence(cols[side],h*J),
                 'groups':[(1<<h)-1<<r*h for r in range(J)],
                 'hash':K.packed_sha([side,cols[side]])} for side in 'XZ'}
    return model,cases


def trial(h,L,J,seed,w=6,vary_slopes=False):
    model,cases=make_fake(h,L,J,seed,vary_slopes=vary_slopes)
    sym=O.certified_translation(model,cases)
    assert sym['period']==1 if not vary_slopes else sym['period']>=1
    with tempfile.TemporaryDirectory() as td:
        out=pathlib.Path(td)
        for side in 'XZ':
            case=cases[side];expected={}
            for root in range(model['n']):
                r=K.enumerate_circuits_root(case['cols'],case['checks'],root,w,
                                             group_masks=case['groups'])
                assert r['complete']
                expected[root]=set(map(tuple,r['supports']))
                if root%h<sym['period']:
                    doc={k:v for k,v in r.items() if k!='progress'}
                    doc.update(side=side,root=root,w=w,version=K.VERSION,
                               domain_sha256=case['hash'])
                    doc['self_sha256']=K.packed_sha(doc)
                    K.atomic_json(K.rooted_path(out,side,root),doc)
            for block in range(L):
                assert O.block_can_close(out,side,block,case,w,sym)
            for root in range(model['n']):
                doc=K.verify_entry(K.rooted_path(out,side,root),side,root,case,w)
                assert set(map(tuple,doc['supports']))==expected[root],(h,L,J,seed,side,root)
        # A maliciously replaced derived root MUST be rejected.
        path=K.rooted_path(out,'X',1)
        wrong=json.loads(path.read_text());wrong['supports'].append([1]);
        wrong['self_sha256']=K.packed_sha({k:v for k,v in wrong.items() if k!='self_sha256'})
        K.atomic_json(path,wrong)
        try:O.block_can_close(out,'X',0,cases['X'],w,sym)
        except ValueError:pass
        else:raise AssertionError('Wrong orbit-derived root not detected')


def main():
    for seed in range(25):trial(3+(seed%2),3+(seed%2),2,seed,w=6)
    for seed in range(15):trial(4+(seed%2)*2,3,2,seed+100,w=6,vary_slopes=True)
    # Real P=192 instance, direct edge check on ALL columns on both sides.
    import apm_construct as A
    file=pathlib.Path(__file__).with_name('known_d14_reachable_family.json')
    data=json.loads(file.read_text(encoding='utf8'))
    P,g,dirs,family,conf=A.make_spec(data)
    m=S.parse_model(conf);cases=K.cases_for_model(m)
    sym=O.certified_translation(m,cases)
    assert sym['period']==24 and sym['order']==4,sym
    # For a trivial final block, canonical roots can be independently enumerated
    # then closed to all 96 roots; no early claim about other blocks.
    with tempfile.TemporaryDirectory() as td:
        out=pathlib.Path(td)
        for side in 'XZ':
            case=cases[side]
            for root in range(11*96,11*96+24):
                r=K.enumerate_circuits_root(case['cols'],case['checks'],root,12,
                                             group_masks=case['groups'],node_limit=10000)
                assert r['complete'],(side,root)
                doc={k:v for k,v in r.items() if k!='progress'}
                doc.update(side=side,root=root,w=12,version=K.VERSION,
                           domain_sha256=case['hash'])
                doc['self_sha256']=K.packed_sha(doc)
                K.atomic_json(K.rooted_path(out,side,root),doc)
            assert O.block_can_close(out,side,11,case,12,sym)
            for root in range(11*96,12*96):
                K.verify_entry(K.rooted_path(out,side,root),side,root,case,12)
        assert not K.rooted_path(out,'X',0).exists()
    print('PASS_ORBIT_A 40 independent toy kernels vs full rooted enumeration; '
          'tamper rejected; P192 both sides period24/order4 all edges; '
          'last 96 roots/side completed from 24 exact canonical roots')

if __name__=='__main__':main()
