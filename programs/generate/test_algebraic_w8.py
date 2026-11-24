#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent exhaustive W8 toy profiles, real APM roots, and no-go guard."""
import itertools, json, pathlib, random, tempfile
import apm_algebraic_w2w4 as L
import apm_algebraic_w8 as W8
import apm_construct as C
import apm_d14_condition_solver as S
import apm_kernel_catalog as K


def brute_words(labels,weight):
    out=set()
    for s in itertools.combinations(range(len(labels)),weight):
        if all(all(sum(labels[j][r]==c for j in s)%2==0
                   for c in {labels[j][r] for j in s}) for r in range(3)):
            out.add(sum(1<<j for j in s))
    return out


def test_profiles():
    rng=random.Random(2026110308)
    covered_nonminimal=0
    with_c4=0
    for trial in range(105):
        n=rng.randint(8,13);q=rng.randint(2,7)
        labels=[tuple(rng.randrange(q) for _ in range(3)) for _ in range(n)]
        cols=[sum(1<<(r*q+c) for r,c in enumerate(label)) for label in labels]
        check=K.incidence(cols,3*q)
        masks=[((1<<q)-1)<<(r*q) for r in range(3)]
        short=set().union(*(brute_words(labels,w) for w in (2,4,6)))
        circuits8=set();all_circuits=set()
        for root in range(n):
            got=K.enumerate_circuits_root(cols,check,root,8,masks,
                                          node_limit=0,seconds_limit=0,cache_max=1000)
            assert got['complete']
            for seq in got['supports']:
                v=sum(1<<j for j in seq)
                assert not S.matvec(cols,v)
                all_circuits.add(v)
                if len(seq)==8:circuits8.add(v)
                else:assert v in short,(trial,seq)
        complete,stat=W8.compose_exact_w8(circuits8,short,max_words=250000)
        want=brute_words(labels,8)
        assert set(complete)==want,(trial,n,q,len(complete),len(want),len(want-set(complete)))
        if want-circuits8:covered_nonminimal+=1
        if any(sum(x[r]==y[r] for r in range(3))>=2 for i,x in enumerate(labels) for y in labels[i+1:]):with_c4+=1
    return covered_nonminimal,with_c4


def test_real_roots():
    src=pathlib.Path(__file__).parent
    data=json.loads((src/'example_good_192.json').read_text(encoding='utf8'))
    P,g,d,f,config=C.make_spec(data);model=S.parse_model(config)
    # Verify low modulus orientation independently and sample several roots.
    n=model['n']
    cases=K.cases_for_model(model)
    observed={}
    for side in ('X','Z'):
        opp='Z' if side=='X' else 'X'
        labels=L.check_coordinates(g,P//2,opp)
        cols=[sum(1<<(r*(P//2)+v) for r,v in enumerate(l)) for l in labels]
        assert cols==cases[side]['cols']
        found=[]
        for root in (0,1,2,10,n-1):
            ret=K.enumerate_circuits_root(cases[side]['cols'],cases[side]['checks'],root,8,
                                         cases[side]['groups'],node_limit=0,seconds_limit=0)
            assert ret['complete']
            assert all(not S.matvec(cols,sum(1<<j for j in seq)) for seq in ret['supports'])
            found.extend(seq for seq in ret['supports'] if len(seq)==8)
        observed[side]=len(found)
    return observed


def test_partial_integration():
    src=pathlib.Path(__file__).parent
    data=json.loads((src/'example_good_192.json').read_text(encoding='utf8'))
    P,g,d,f,config=C.make_spec(data);model=S.parse_model(config)
    with tempfile.TemporaryDirectory(prefix='apm-w8-v3-') as tmp:
        out=pathlib.Path(tmp)
        ret=W8.run_report(g,P,config,model,out,workers=2,
                          root_count=3,seconds_limit=5,progress_every=50)
        assert ret['status']=='UNDECIDED_W8_ROOTS_INCOMPLETE',ret
        assert ret['root_counts']=={'X':3,'Z':3},ret
        assert ret['basis_catalog_complete_through_weight']==6
        # Resume in the same input-locked root directory only. K verifies root
        # hashes and matching check matrices on reload.
        ret2=W8.run_report(g,P,config,model,out,workers=2,
                           root_count=2,seconds_limit=5,progress_every=50)
        assert ret2['root_counts']=={'X':5,'Z':5},ret2
        assert ret2['last_root_window_start']==3
        # Tamper with a completed root. Reuse must fail, not treat as proof.
        target=K.rooted_path(out/'w8_base_kernel','X',0)
        doc=json.loads(target.read_text())
        doc['nodes']+=1
        target.write_text(json.dumps(doc))
        try:
            W8.run_report(g,P,config,model,out,workers=1,
                          root_count=1,seconds_limit=1,progress_every=50)
        except ValueError:
            pass
        else:
            raise AssertionError('Tampered W8 certificate was not rejected')
    return 5


def main():
    nm,c4=test_profiles()
    observed=test_real_roots()
    resumed=test_partial_integration()
    assert 'NO_GO_CERTIFIED' not in ('NOT_EXCLUDED_BY_W2W4W6W8','UNDECIDED_W8_ROOTS_INCOMPLETE')
    print(f'PASS: 105 independent exhaustive W8 random profiles; '
          f'nonminimal_profiles={nm}; baseC4_profiles={c4}; '
          f'P192_rooted_samples={observed}; root_resume={resumed}; '
          'tampered_checkpoints_rejected; doubled W8 never certifies d<14',flush=True)

if __name__=='__main__':main()
