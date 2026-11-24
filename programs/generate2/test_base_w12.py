#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V5 independent W10/W12 unit checks and fresh rooted integration tests."""
import gzip, hashlib, itertools, json, pathlib, random, tempfile
import apm_base_w12 as BW
import apm_physical_w12 as PH
import apm_d14_condition_solver as S
import apm_kernel_catalog as K


def all_words(cols,w=12):
    n=len(cols)
    return {v for v in range(1,1<<n)
            if v.bit_count()<=w and S.matvec(cols,v)==0}


def independent_circuits(cols,w=12):
    words=all_words(cols,w)
    return {v for v in words
            if not any(u!=v and (u&v)==u for u in words)}


def test_random():
    rng=random.Random(11242026)
    for case in range(90):
        n=rng.randint(5,11);m=rng.randint(2,6)
        # Odd-weight columns guarantee an even-weight kernel, as in APM.
        choices=[x for x in range(1,1<<m) if x.bit_count()%2]
        cols=[rng.choice(choices) for _ in range(n)]
        expected=all_words(cols)
        root_circuits=set()
        checks=K.incidence(cols,m)
        for root in range(n):
            doc=K.enumerate_circuits_root(cols,checks,root,12,
                seconds_limit=0,node_limit=0)
            assert doc['complete']
            for seq in doc['supports']:
                root_circuits.add(sum(1<<j for j in seq))
        assert root_circuits==independent_circuits(cols),case
        got,joins=BW.compose_with_limit(root_circuits,max_joins=0,max_words=0)
        assert got==expected,(case,len(got),len(expected))
        if root_circuits:
            partial=set(sorted(root_circuits)[:2])
            got,_=BW.compose_with_limit(partial,max_joins=0,max_words=0)
            assert got<=expected
    try:BW.compose_with_limit({3,12,48},max_joins=1)
    except BW.ResourceLimit:pass
    else:raise AssertionError('join cap not enforced')


def add_lower_artifacts(root,g,P,data,model,n):
    col=model['colsB']['Z']; allw=all_words(col)
    assert allw==all_words(model['colsB']['X'])
    for name,weights in [("algebraic_w2w4",(2,4)),("algebraic_w6",(6,)),("algebraic_w8",(8,))]:
        seq=[list(S.bit_positions(v)) for v in sorted(allw) if v.bit_count() in weights]
        archive=root/(name+'_supports.json.gz')
        content={'P':P,'seed_sha256':K.packed_sha(g),
                 'supports':{'X':seq,'Z':seq}}
        with gzip.open(archive,'wt',encoding='utf8') as f:json.dump(content,f)
        report={'basis_catalog_complete_through_weight':max(weights),
                'support_archive':archive.name,
                'support_archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
                'seed_sha256':K.packed_sha(g)}
        K.atomic_json(root/(name+'_report.json'),report)


def test_rooted_and_physical():
    # Entirely generated toy model; not a past APM support list.
    # All B columns have odd weight. Parity-even kernel with W10 words.
    data={'n':10,'m':1,'s':1,
          'B_X_rows':[(1<<10)-1],'B_Z_rows':[(1<<10)-1],
          'T_X_0_rows':[0],'T_Z_0_rows':[0],
          'T_X_direction_rows':[[0]],'T_Z_direction_rows':[[0]]}
    model=S.parse_model(data)
    P=192; g={'a':[1]*6,'b':[0]*6,'c':[1]*6,'d':[0]*6}
    with tempfile.TemporaryDirectory() as d:
        root=pathlib.Path(d)
        add_lower_artifacts(root,g,P,data,model,10)
        # First only 3 rooted cases each; must NOT claim W10 completeness.
        K.run(data,root/'base_kernel',w=12,workers=1,root_count=3,
              seconds_limit=0,node_limit=0,progress_every=100)
        r,part=BW.compile_report(g,P,model,root)
        assert r['basis_catalog_complete_through_weight']==8,r
        assert r['root_counts']=={'X':3,'Z':3},r
        assert set(part['X'])<=all_words(model['colsB']['Z'])
        # A signed unfinished-root progress witness is admissible for
        # negative-only use, after a NEW independent syndrome/rank check.
        case=K.cases_for_model(model)['X']
        cp=K.progress_path(root/'base_kernel','X',4)
        state={'stack':[], 'found':[[4,5]], 'seen':[], 'nodes_total':1}
        signed={'version':K.VERSION,'domain_sha256':case['hash'],
                'w':12,'root':4,'side':'X','state':state}
        signed['self_sha256']=K.packed_sha(signed)
        K.atomic_gzip_json(cp,signed)
        c,cc,ps=BW.collect_roots(model,root/'base_kernel')
        assert cc['X'] and ps['X']['verified_progress_circuits_used']==1
        signed['state']['found']=[[4,6,7]] # nonzero syndrome
        signed['self_sha256']=K.packed_sha({k:v for k,v in signed.items() if k!='self_sha256'})
        K.atomic_gzip_json(cp,signed)
        try:BW.collect_roots(model,root/'base_kernel')
        except ValueError:pass
        else:raise AssertionError('Invalid signed physical base witness accepted')
        cp.unlink()
        # The consumer must reject tampering, and the partial run must
        # remain negative-only even with a bad direction.
        bad=PH.run_report(g,P,model,root,progress_every=0)
        assert bad['status']=='NO_GO_CERTIFIED',bad
        a=root/'algebraic_w10w12_supports.json.gz'
        data0=a.read_bytes();a.write_bytes(b'bad')
        try:BW.load_checked(g,P,model,root)
        except ValueError:pass
        else:raise AssertionError('modified archive accepted')
        a.write_bytes(data0)
        assert BW.load_checked(g,P,model,root)[0]['root_counts']=={'X':3,'Z':3}
        # Finish all rooted cases and prove exact W10 catalog.
        K.run(data,root/'base_kernel',w=12,workers=1,root_count=0,
              seconds_limit=0,node_limit=0,progress_every=100)
        r,words=BW.compile_report(g,P,model,root)
        assert r['basis_catalog_complete_through_weight']==12,r
        assert r['records']['X']['W10_count']==1
        assert r['records']['Z']['W10_count']==1
        for side in ('X','Z'):
            assert set(words[side])==all_words(model['colsB'][side])
        r2,again=BW.load_checked(g,P,model,root)
        assert r2['support_archive_sha256']==r['support_archive_sha256']
        assert set(again['X'])==set(words['X'])
        res=PH.run_report(g,P,model,root,progress_every=0)
        assert res['status']=='NO_GO_CERTIFIED'
        assert res['basis_catalog_complete_through_weight']==12

if __name__=='__main__':
    test_random()
    test_rooted_and_physical()
    print('PASS_BASE_W12: 90 independent exhaustive even-kernel profiles, rooted W10 completeness, verified incomplete-root W12 witness and partial negative proof, full closed catalog, checksum tamper rejection, symbolic physical no-go')
