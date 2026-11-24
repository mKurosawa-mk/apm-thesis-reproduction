#!/usr/bin/env python3
"""W18/P384 bounds, proof replay, and small brute-force soundness tests.
Does not claim a full physical d>=20 run.
"""
from __future__ import annotations
import itertools, json, random, subprocess, tempfile
from pathlib import Path
import apm_kernel_catalog as K
import apm_okada_A_adapter as A
import apm_d14_condition_solver as S
import apm_construct as C

def rank(arr):
    piv={}
    for v in arr:
        while v:
            i=v.bit_length()-1
            if i in piv:v^=piv[i]
            else:piv[i]=v;break
    return len(piv)

def main():
    with tempfile.TemporaryDirectory(prefix='p384w18_') as tmp:
        folder=Path(tmp);gen,chk=A.binaries(folder)
        # Small EXACT brute-force circuit comparison on 576-row graphs;
        # repeated columns create nontrivial two-column circuits at high row ids.
        rng=random.Random(12621);num=0
        for trial in range(6):
            n=10;h=192;m=576
            cols=[tuple(r*h+rng.randrange(h) for r in range(3)) for _ in range(n)]
            cols[1]=cols[0]
            cols[2]=(191,383,575)  # Exercise all 9*64 bit slots.
            bitcols=[sum(1<<r for r in v) for v in cols]
            graph=folder/f'graph_{trial}.txt'
            graph.write_text('\n'.join([f'{n} {m} {n}',
                *(' '.join(map(str,v)) for v in cols),
                *(str(i) for i in range(n))])+'\n')
            for w in (4,8,12,16,18):
                for root in (0,2):
                    proof=folder/'proof.bin'
                    got=subprocess.run([str(gen),str(graph),str(w),str(root),'1',
                        '20000000','10','combined','--hits',f'--proof={proof}'],
                        capture_output=True,text=True)
                    assert got.returncode==0,(got.stderr,got.stdout)
                    audit=subprocess.run([str(chk),str(graph),str(proof),str(root),str(w),'20000000'],
                        capture_output=True,text=True)
                    assert audit.returncode==0,(audit.stderr,audit.stdout)
                    v=json.loads(audit.stdout)
                    truth=[]
                    for k in range(1,n+1):
                        if k>w:break
                        for subset in itertools.combinations(range(root,n),k):
                            if subset[0]!=root:continue
                            syn=0
                            for ix in subset:syn ^= bitcols[ix]
                            if syn==0 and rank(bitcols[i] for i in subset)==k-1:
                                truth.append(list(subset))
                    assert sorted(map(tuple,v['hits']))==sorted(map(tuple,truth)),(trial,w,root)
                    assert sorted(map(tuple,json.loads(got.stdout)['hits']))==sorted(map(tuple,truth))
                    num+=1
        # Circuit->all kernel words exactness through W18 on small n.
        rng=random.Random(51181)
        for rep in range(14):
            n=10;cols=[rng.randrange(1<<8) for _ in range(n)]
            circuits=[]
            for m in range(1,1<<n):
                if S.matvec(cols,m):continue
                members=list(S.bit_positions(m))
                if rank(cols[j] for j in members)==len(members)-1:
                    circuits.append(tuple(members))
            result=set(K.compose_small_kernels(circuits,18))
            expected={m for m in range(1,1<<n) if not S.matvec(cols,m)}
            assert result==expected,(rep,result^expected)
            if circuits:
                try:K.compose_small_kernels(circuits,18,max_words=1)
                except MemoryError:pass
                else:raise AssertionError('Resource cap was not enforced')
        # High-weight R correction enumeration has a deterministic fail-closed
        # resource limit; a partial obstruction list MUST NOT yield a certificate.
        tiny={'n':16,'m':1,'s':1,'B_X_rows':[0],'B_Z_rows':[0],
              'T_X_0_rows':[0],'T_Z_0_rows':[0],
              'T_X_direction_rows':[[0]],'T_Z_direction_rows':[[0]]}
        model0=S.parse_model(tiny)
        high_catalog={'X':[sum(1<<i for i in range(10))],'Z':[]}
        try:
            S.analyze(model0,high_catalog,threshold=18,max_raw_corrections=1,
                      progress_every=0)
        except S.ResourceLimit as exc:
            assert 'EXACT_R_ENUMERATION_RESOURCE_LIMIT' in str(exc)
        else:raise AssertionError('High budget returned without resource cap')
        # Real P384 source input is structurally accepted, independent of d20 success.
        raw=json.loads((Path(__file__).parent/'example_384.json').read_text())
        raw['target_distance']=20
        P,g,dirs,family,config=C.make_spec(raw)
        assert P==384 and len(dirs)==11
        assert A.MAX_CHECK_ROWS==576
        model=S.parse_model(config)
        assert model['m']==576 and model['n']==2304
        cases=K.cases_for_model(model)
        sym=__import__('apm_orbit_catalog').certified_translation(model,cases)
        for side in 'XZ':
            graph,digest,roots=A.make_graph(cases[side],sym,side,folder)
            assert roots and graph.is_file() and digest
        print('PASS_P384_W18_EXTENSION: verified C++ proofs vs brute roots',num,
            'kernel composition 14 trials, P384 576-row graph generated; no d20 success claimed')
if __name__=='__main__':main()
