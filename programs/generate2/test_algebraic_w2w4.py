#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent small exhaustive checks, plus real-seed regression from coefficients."""
import itertools,json,pathlib,random,tempfile,types
import apm_algebraic_w2w4 as L
import apm_d14_condition_solver as S
import apm_construct as U


def brute_kernel(labels,q):
    col=[sum(1<<(r*q+y) for r,y in enumerate(t)) for t in labels]
    n=len(labels)
    return {w:{sum(1<<k for k in c) for c in itertools.combinations(range(n),w)
                 if not S.matvec(col,sum(1<<k for k in c))} for w in (2,4)}


def brute_doubled_agrees(model,words):
    s,n,m=model['s'],model['n'],model['m']
    safe,_=L.doubled_necessary_conditions(model,words,max_kernel_dim=8)
    for z in range(1<<s):
        zfix=[(1<<j,(z>>j)&1) for j in range(s)]
        css=model['css_space'] is not None and model['css_space'].add_many(zfix) is not None
        pred=css and any(sp.add_many(zfix) is not None for sp in safe)
        actual=css
        if css:
            for side in ('X','Z'):
                B=model['B'+side];t0=model['T'+side+'0'];ts=model['T'+side+'d']
                tt=[v for v in t0]
                for j in range(s):
                    if z>>j&1:tt=[a^b for a,b in zip(tt,ts[j])]
                r1=[(b^t)|(t<<n) for b,t in zip(B,tt)]
                r2=[t|((b^t)<<n) for b,t in zip(B,tt)]
                basis=S.row_basis(r1+r2)
                if any(S.reduce(p|(p<<n),basis) for p in words[side]):
                    actual=False
                    break
        assert bool(pred)==bool(actual),(z,pred,actual)


def test():
    rng=random.Random(50350)
    nchecks=0
    for q in (1,2,3,4):
        for rep in range(26):
            n=rng.randint(4,10)
            labels=[tuple(rng.randrange(q) for _ in range(3)) for _ in range(n)]
            r=L.enumerate_w2w4_from_labels(labels,q,max_pairs=500,max_words=5000)
            want=brute_kernel(labels,q)
            assert set(r['W2'])==want[2] and set(r['W4'])==want[4],(q,rep)
            nchecks+=1
    # Arbitrary finite CSS linear models to verify doubled-locus quantifiers
    # against full two-sheet rowspace, not only symbolic code self-consistency.
    random_css_tests=0
    for rep in range(45):
        n=8;m=3;s=3
        bx=[rng.randrange(1<<n) for _ in range(m)]
        bz=[rng.randrange(1<<n) for _ in range(m)]
        if any((a&b).bit_count()%2 for a in bx for b in bz):
            # force CSS via nullspace generation
            bz=[]
            for _ in range(m):
                while True:
                    b=rng.randrange(1<<n)
                    if all((a&b).bit_count()%2==0 for a in bx):break
                bz.append(b)
        if any(len(S.dependencies(x))>2 for x in (bx,bz)):continue
        d={'n':n,'m':m,'s':s,'B_X_rows':bx,'B_Z_rows':bz,
           'T_X_0_rows':[rng.randrange(1<<n) for _ in range(m)],
           'T_Z_0_rows':[rng.randrange(1<<n) for _ in range(m)],
           'T_X_direction_rows':[[rng.randrange(1<<n) for _ in range(m)] for _ in range(s)],
           'T_Z_direction_rows':[[rng.randrange(1<<n) for _ in range(m)] for _ in range(s)]}
        model=S.parse_model(d)
        words={}
        for side,opp in [('X','Z'),('Z','X')]:
            words[side]=[p for p in range(1,1<<n) if p.bit_count() in (2,4)
                         and S.matvec(model['colsB'][opp],p)==0]
        brute_doubled_agrees(model,words)
        random_css_tests+=1
    assert random_css_tests>=20
    here=pathlib.Path(__file__).resolve().parent
    for fname in ('example_good_192.json','seed_bad_192.json','example_384.json'):
        d=json.loads((here/fname).read_text(encoding='utf8'))
        P,g,_,_,conf=U.make_spec(d)
        model=S.parse_model(conf)
        rep,words=L.run_report(g,P,model)
        for side in 'XZ':
            opp='Z' if side=='X' else 'X'
            assert all(S.matvec(model['colsB'][opp],v)==0 for v in words[side])
        if fname=='example_good_192.json':
            assert all(rep['records'][side]['W2_count']==0 and rep['records'][side]['W4_count']==0 for side in 'XZ')
            assert rep['status']=='NOT_EXCLUDED_BY_W2W4'
        elif fname=='seed_bad_192.json':
            assert rep['status']=='NO_GO_CERTIFIED'
            assert rep['reason']=='ONE_STAGE_WEIGHT4_CAPACITY'
            side=rep['side'];witnesses=rep['independent_quotient_witnesses']
            assert len(witnesses)==3
            basis=S.row_basis(model['B'+side]);reduced=[S.reduce(sum(1<<x for x in v),basis) for v in witnesses]
            assert len(S.row_basis(reduced))==3
        else:
            assert rep['status']=='NOT_EXCLUDED_BY_W2W4'
    # Strong validation that resource limits cannot lead to a false certificate.
    try:
        L.enumerate_w2w4_from_labels([(0,0,0)]*8,1,max_pairs=1)
        raise AssertionError('expected resource limit')
    except L.ResourceLimit:pass
    print('PASS W2/W4 algebraic pair parity vs',nchecks,'independent brute catalogs;'
          'doubled affine constraints vs',random_css_tests,'physical two-sheet rowspace models;'
          'P=192/P=384 regression and resource safety')


if __name__=='__main__':test()
