#!/usr/bin/env python3
"""Independent small-graph oracle and Stage-A checkpoint/proof/tamper tests."""
from __future__ import annotations
import hashlib,itertools,json,random,subprocess,tempfile
from pathlib import Path
import apm_okada_A_adapter as A
import apm_kernel_catalog as K
import apm_construct as Construct
import apm_d14_condition_solver as Solver


def gf2_rank(values):
    pivots={}
    for x in values:
        while x:
            k=x.bit_length()-1
            if k in pivots:x^=pivots[k]
            else:pivots[k]=x;break
    return len(pivots)


def small_graph_trials(gen,checker,tmp):
    rng=random.Random(49116);passed=0;negative=0
    for rep in range(20):
        h=rng.randrange(2,5);m=3*h;n=rng.randrange(5,10)
        cols=[tuple(r*h+rng.randrange(h) for r in range(3)) for _ in range(n)]
        bitcols=[sum(1<<r for r in c) for c in cols]
        content='\n'.join([f'{n} {m} {n}',*(' '.join(map(str,c)) for c in cols),*(str(r) for r in range(n))])+'\n'
        graph=tmp/f'g{rep}.txt';graph.write_text(content)
        for W in (4,6,8,10,12,16):
            for root in range(n):
                trace=tmp/'proof.bin'
                p=subprocess.run([str(gen),str(graph),str(W),str(root),'1','10000000','30','combined','--hits',f'--proof={trace}'],capture_output=True,text=True)
                assert p.returncode==0,(rep,W,root,p.stderr)
                got=json.loads(p.stdout)
                cert=subprocess.run([str(checker),str(graph),str(trace),str(root),str(W),'10000000'],capture_output=True,text=True)
                assert cert.returncode==0,(rep,W,root,cert.stderr)
                chk=json.loads(cert.stdout)
                assert chk['status']=='VERIFIED_COMPLETE_ROOT'
                assert chk['hits']==sorted(chk['hits'])
                # Separate brute-force all combinations; circuits are minimal dependent sets.
                goal=[]
                for k in range(1,min(W,n)+1):
                    for indices in itertools.combinations(range(root,n),k):
                        if indices[0]!=root:continue
                        xor=0
                        for i in indices:xor^=bitcols[i]
                        if xor==0 and gf2_rank(bitcols[i] for i in indices)==k-1:
                            goal.append(list(indices))
                assert sorted(map(tuple,chk['hits']))==sorted(map(tuple,goal)),(rep,W,root)
                assert sorted(map(tuple,got['hits']))==sorted(map(tuple,goal))
                passed+=1
                if not negative and len(trace.read_bytes())>2:
                    bad=tmp/'bad.bin';bytearray0=bytearray(trace.read_bytes());bytearray0[0]=88 if bytearray0[0]!=88 else 89
                    bad.write_bytes(bytearray0)
                    corrupted=subprocess.run([str(checker),str(graph),str(bad),str(root),str(W),'10000000'],capture_output=True,text=True)
                    assert corrupted.returncode!=0
                    negative+=1
    print('SMALL_BRUTE_ORACLE_ROOT_COMPARISONS',passed,'CERT_TAMPER_REJECTIONS',negative)
    return passed


def real_seed_partial(tmp):
    doc=json.loads((Path(__file__).parent/'example_good_192.json').read_text())
    _,_,_,_,cfg=Construct.make_spec(doc)
    folder=tmp/'partial'
    part=A.run(cfg,folder,w=12,root_count=1,node_limit=50,seconds_limit=3,workers=2)
    assert part['status']=='PARTIAL_OR_LOWER_WEIGHT_CATALOG'
    assert part['root_counts']=={'X':0,'Z':0}
    check=A.verify_proof_package(cfg,folder,only_completed=True,workers=2)
    assert check['status']=='INCOMPLETE'
    part=A.run(cfg,folder,w=12,root_count=1,node_limit=30000000,seconds_limit=60,workers=2)
    assert part['root_counts']=={'X':1,'Z':1}
    check=A.verify_proof_package(cfg,folder,only_completed=True,workers=2)
    assert check['status']=='INCOMPLETE'
    cases=K.cases_for_model(Solver.parse_model(cfg))
    for side in 'XZ':
        K.verify_entry(K.rooted_path(folder,side,0),side,0,cases[side],12)
    # Tampering with a gz proof MUST fail even if original legacy root JSON remains.
    trace,_=A.paths(folder,'X',0)
    saved=trace.read_bytes();trace.write_bytes(saved[:-1]+bytes([saved[-1]^1]))
    try:
        A.verify_proof_package(cfg,folder,only_completed=True,workers=2)
    except ValueError:pass
    else:raise AssertionError('Tampered proof was accepted')
    trace.write_bytes(saved)
    print('REAL_SEED_PARTIAL_SAFETY PASS','PROOF_ROOTS',part['root_counts'])


def main():
    with tempfile.TemporaryDirectory(prefix='okada_stage_a_test_') as d:
        tmp=Path(d)
        gen,checker=A.binaries(tmp)
        small_graph_trials(gen,checker,tmp)
        real_seed_partial(tmp)
    print('TEST_OKADA_ADAPTER PASS')

if __name__=='__main__':main()
