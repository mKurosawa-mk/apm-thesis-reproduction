#!/usr/bin/env python3
"""Fast regression tests; all data are freshly constructed from coefficients."""
import json, pathlib, tempfile, types
import apm_construct as U
import apm_d14_condition_solver as S

def test():
    here=pathlib.Path(__file__).resolve().parent
    bad=json.loads((here/'seed_bad_192.json').read_text())
    good=json.loads((here/'example_good_192.json').read_text())
    g384=json.loads((here/'example_384.json').read_text())
    for data in (bad,good,g384):
        P,g,dirs,fam,conf=U.make_spec(data)
        assert U.try_seed_valid(g,P)['ABC']
        model=S.parse_model(conf)
        assert model['css_space'] is not None
        # Exact low-module code agreement, including X/Z conventions.
        q=P//2
        for side in 'XZ':
            b=U.rows_from_cols(U.columns(g,q,side),3*q)
            assert b==model['B'+side]
        # A30 affine compiler must agree with direct arithmetic on each bit,
        # and on mixed masks, including nonstandard overlapping bit groups.
        masks=[0]+[1<<i for i in range(len(dirs))]+[1,7,(1<<len(dirs))-1]
        for mask in masks:
            cand=U.changed(g,P,dirs,mask)
            predicted=model['css_space'].add_many([(1<<i,(mask>>i)&1) for i in range(len(dirs))])
            # A30 itself is encoded by a separate independent set of equations.
            a=S.Space(len(dirs)).add_many(U.required_A_equations(g,P,dirs))
            assert (a.add_many([(1<<i,(mask>>i)&1) for i in range(len(dirs))]) is not None)==U.abc_ab(cand,P)['A']
    with tempfile.TemporaryDirectory() as temp:
        opts=types.SimpleNamespace(stage='screen',deep_screen=False)
        r=U.run(bad,pathlib.Path(temp)/'bad',opts)
        assert r['status']=='NO_GO_CERTIFIED',r
        assert r['no_go']['reason']=='TWO_STAGE_WEIGHT2_CAPACITY'
        assert r['no_go']['inequality'][0]>r['no_go']['inequality'][1]
        s=U.run(good,pathlib.Path(temp)/'good',opts)
        assert s['status']=='UNDECIDED',s
        t=U.run(g384,pathlib.Path(temp)/'P384',opts)
        assert t['status']=='UNDECIDED',t
        # B/C invalid example must not be treated as a distance certificate.
        g96=json.loads(json.dumps(good));g96['P']=96
        g96['seed']={k:[x%96 for x in v] for k,v in g96['seed'].items()}
        x=U.run(g96,pathlib.Path(temp)/'invalid96',opts)
        # Current constructor accepts non-ABC initial seeds as inputs because
        # A/B may repair them; screen must not issue a positive guarantee.
        assert not U.try_seed_valid(g96['seed'],96)['ABC']
        assert x['status']=='UNDECIDED' and x['stage']=='D',x
        assert 'certified_lower_bound' not in x,x
    print('PASS: 3 ABC-valid seed inputs (P192/P384), low-mod orientation, A30 exact affine compiler, sound no-go and undecided statuses')

if __name__=='__main__':test()
