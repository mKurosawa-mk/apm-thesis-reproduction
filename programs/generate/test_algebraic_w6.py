#!/usr/bin/env python3
"""Independent W6 brute force and integrated basis regressions."""
import itertools,json,pathlib,random,time
import apm_algebraic_w6 as W
import apm_algebraic_w2w4 as L
import apm_construct as C
import apm_d14_condition_solver as S
from test_algebraic_w2w4 import brute_doubled_agrees


def brute_w6(labels):
    result=set()
    for support in itertools.combinations(range(len(labels)),6):
        if all(all(sum(labels[j][r]==c for j in support)%2==0
                   for c in {labels[j][r] for j in support})
               for r in range(3)):
            result.add(sum(1<<j for j in support))
    return result


def main():
    rng=random.Random(2026110306);verified=0;nonempty=0;with_c4=0
    for trial in range(160):
        n=rng.randrange(6,13)
        q=rng.randrange(2,10)
        labels=[tuple(rng.randrange(q) for _ in range(3)) for _ in range(n)]
        got=set(W.enumerate_w6_from_labels(labels,q,max_pairs=100000,
                   max_words=250000,max_partner_triplets=100000)['W6'])
        want=brute_w6(labels)
        assert got==want,(trial,n,q,len(got),len(want),[sorted(S.bit_positions(x)) for x in want-got][:3])
        if want:nonempty+=1
        if any(sum(t[r]==u[r] for r in range(3))>=2
               for i,t in enumerate(labels) for u in labels[i+1:]):with_c4+=1
        verified+=1
    # W6 algebraic catalog is also correct on actual Kasai/APM seeds.
    for name in ('example_good_192.json','seed_bad_192.json'):
        data=json.loads((pathlib.Path(__file__).parent/name).read_text())
        P,g,dirs,fam,config=C.make_spec(data)
        model=S.parse_model(config)
        summary,words=W.run(g,P,model,max_pairs=3500000,
                            max_words=250000,max_partner_triplets=5000000)
        for side in ('X','Z'):
            for mask in words[side]:
                assert mask.bit_count()==6
                assert S.matvec(model['colsB']['Z' if side=='X' else 'X'],mask)==0
        print(f'APM={name} W6_X={summary["X"]["W6_count"]} W6_Z={summary["Z"]["W6_count"]}',flush=True)
    # Check exact algebraic doubled-absorption conditions at weight six
    # against full physical two-sheet stabilizer membership on tiny CSS models.
    doubled_trials=0
    for trial in range(25):
        n=8;m=3;s=3
        bx=[rng.randrange(1<<n) for _ in range(m)]
        bz=[]
        for _ in range(m):
            valid=[x for x in range(1<<n)
                   if all((v&x).bit_count()%2==0 for v in bx)]
            bz.append(rng.choice(valid))
        model=S.parse_model({'n':n,'m':m,'s':s,
            'B_X_rows':bx,'B_Z_rows':bz,
            'T_X_0_rows':[rng.randrange(1<<n) for _ in range(m)],
            'T_Z_0_rows':[rng.randrange(1<<n) for _ in range(m)],
            'T_X_direction_rows':[[rng.randrange(1<<n) for _ in range(m)] for _ in range(s)],
            'T_Z_direction_rows':[[rng.randrange(1<<n) for _ in range(m)] for _ in range(s)]})
        words={side:[v for v in range(1,1<<n) if v.bit_count()==6
                    and S.matvec(model['colsB'][other],v)==0]
               for side,other in [('X','Z'),('Z','X')]}
        # The W2W4 helper performs the same exact theorem for a configurable
        # max weight; exercise it against the independent two-sheet audit.
        safe,_=L.doubled_necessary_conditions(model,words,max_weight=6,max_kernel_dim=8)
        for z in range(1<<s):
            zfix=[(1<<j,(z>>j)&1) for j in range(s)]
            css=model['css_space'] is not None and model['css_space'].add_many(zfix) is not None
            pred=css and any(space.add_many(zfix) is not None for space in safe)
            actual=css
            if css:
                for side in ('X','Z'):
                    B=model['B'+side];tt=list(model['T'+side+'0'])
                    for j in range(s):
                        if z>>j&1:
                            tt=[u^v for u,v in zip(tt,model['T'+side+'d'][j])]
                    r1=[(b^t)|(t<<n) for b,t in zip(B,tt)]
                    r2=[t|((b^t)<<n) for b,t in zip(B,tt)]
                    basis=S.row_basis(r1+r2)
                    if any(S.reduce(p|(p<<n),basis) for p in words[side]):
                        actual=False;break
            assert bool(pred)==bool(actual),(trial,z,pred,actual)
        doubled_trials+=1
    print(f'PASS: {verified} independent exhaustive W6 random profiles; '+
          f'nonempty={nonempty}; baseC4_profiles={with_c4}; '+
          f'weight6_doubled_physical_checks={doubled_trials}; '+
          'both APM P192 orientations and zero syndromes',flush=True)

if __name__=='__main__':main()
