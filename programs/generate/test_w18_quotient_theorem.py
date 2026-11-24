#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent small-model W<=18 checks of local-kernel basis quotient logic.

Does NOT claim any large-P complete enumeration or a newly constructed d20 code.
"""
from __future__ import annotations
import itertools, json, pathlib, random, tempfile
import apm_d14_condition_solver as S
from verify_C_independent import row_basis_coverage_audit, conditions_audit


def mat(rows, v):
    return sum(((r & v).bit_count() & 1)<<i for i,r in enumerate(rows))


def span(rows):
    acc={0}
    for r in rows:acc|={r^v for v in tuple(acc)}
    return acc


def full_physical_rows(B,T,n):
    return [(b^t)|(t<<n) for b,t in zip(B,T)]+[t|((b^t)<<n) for b,t in zip(B,T)]


def independent_safe(model,mask,W):
    n=model['n']; sx=model['s']
    def instance(side):
        B=model['B'+side]
        T=list(model['T'+side+'0'])
        for i in range(sx):
            if (mask>>i)&1:T=[a^b for a,b in zip(T,model['T'+side+'d'][i])]
        return full_physical_rows(B,T,n)
    H={side:instance(side) for side in 'XZ'}
    for side in 'XZ':
        opp='Z' if side=='X' else 'X'
        stabilizers=span(H[side])
        for v in range(1,1<<(2*n)):
            if v.bit_count()<=W and mat(H[opp],v)==0 and v not in stabilizers:
                return False
    return True


def catalog(model,W):
    n=model['n']
    return {side:[p for p in range(1,1<<n) if p.bit_count()<=W and
                  S.matvec(model['colsB']['Z' if side=='X' else 'X'],p)==0]
            for side in 'XZ'}


def random_css_model(rng):
    n,m=5,2
    while True:
        BX=[rng.randrange(1<<n) for _ in range(m)]
        ortho=[v for v in range(1<<n) if mat(BX,v)==0]
        BZ=[rng.choice(ortho) for _ in range(m)]
        if len(span(BX))>=2 and len(span(BZ))>=2:break
    Tpairs=[]
    for _ in range(3):
        while True:
            TX=[rng.randrange(1<<n) for _ in range(m)]
            TZ=[]
            for j in range(m):
                expected=sum((((TX[i]&BZ[j]).bit_count())&1)<<i for i in range(m))
                solutions=[v for v in range(1<<n) if mat(BX,v)==expected]
                if not solutions:break
                TZ.append(rng.choice(solutions))
            if len(TZ)==m:
                Tpairs.append((TX,TZ));break
    return {'n':n,'m':m,'s':2,
            'B_X_rows':BX,'B_Z_rows':BZ,
            'T_X_0_rows':Tpairs[0][0],'T_Z_0_rows':Tpairs[0][1],
            'T_X_direction_rows':[Tpairs[i][0] for i in (1,2)],
            'T_Z_direction_rows':[Tpairs[i][1] for i in (1,2)]}


def nullspace_basis_check():
    # Full-rank X checks, zero Z checks: all logical quotients vanish,
    # but p in C_X has a large local kernel of dimension wt(p).
    n=m=5
    BX=[1<<j for j in range(n)]; BZ=[0]*m
    data={'n':n,'m':m,'s':2, 'B_X_rows':BX,'B_Z_rows':BZ,
          'T_X_0_rows':[0]*m,'T_Z_0_rows':[0]*m,
          'T_X_direction_rows':[[0]*m,[0]*m],
          'T_Z_direction_rows':[[0]*m,[0]*m]}
    model=S.parse_model(data)
    cat=catalog(model,18)
    with tempfile.TemporaryDirectory(prefix='theorem-basis-') as td:
        path=pathlib.Path(td)/'conditions.jsonl'
        with path.open('w',encoding='utf8') as stream:
            safe,stats,_=S.analyze(model,cat,threshold=18,
                max_kernel_dim=0,progress_every=0,max_raw_corrections=None,
                condition_sink=lambda r:stream.write(json.dumps(r)+'\n'))
        assert {z for z in range(4) if any(
            all(((eq[1]&z).bit_count()&1)==eq[2] for eq in sp.eqs)
            for sp in safe)}=={0,1,2,3}
        assert stats['max_local_kernel_dimension']==5,stats
        report=row_basis_coverage_audit(path,model,18)
        assert report['basis_groups_checked']>0,report
        assert conditions_audit(path,0)['row_quotient']==stats['row_quotient_conditions']
        records=path.read_text(encoding='utf8').splitlines()
        # Deliberately remove a basis-vector test from a COMPLETE row group.
        tampered=[];dropped=False
        for line in records:
            rec=json.loads(line)
            if not dropped and rec.get('type')=='row_quotient' and rec.get('p')=='0x1' and rec.get('R')=='0x0' and rec.get('local_kernel_z')!='0x0':
                dropped=True;continue
            tampered.append(line)
        assert dropped
        path.write_text('\n'.join(tampered)+'\n',encoding='utf8')
        try:row_basis_coverage_audit(path,model,18)
        except ValueError as ex:assert 'ROW_QUOTIENT_BASIS_INCOMPLETE' in str(ex),ex
        else:raise AssertionError('Missing local basis test was accepted by C')
    # Artificial local kernel dimension 5 must NOT be limited by --max-kernel-dim=1.
    # The latter only controls K_M full-span symbolic expansion; here 0 means unlimited.
    return report['basis_groups_checked']


def random_brute_check():
    rng=random.Random(20261118)
    comparisons=0
    for trial in range(8):
        model=S.parse_model(random_css_model(rng))
        for W in (4,8,12,18):
            cat=catalog(model,W)
            safe,_,_=S.analyze(model,cat,threshold=W,max_kernel_dim=0,
                  progress_every=0,max_raw_corrections=None)
            for z in range(4):
                expected=independent_safe(model,z,W)
                got=any(all(((mask&z).bit_count()&1)==bit for _,mask,bit in sp.eqs)
                        for sp in safe)
                assert got==expected,(trial,W,z,got,expected)
                comparisons+=1
    return comparisons


def main():
    groups=nullspace_basis_check()
    count=random_brute_check()
    print(f'PASS_W18_QUOTIENT_THEOREM: {count} exact symbolic-vs-physical checks; '
          f'{groups} local-basis C audit groups; missing-basis tamper rejected; '
          'NO P384 W18 catalog completion or d20 construction claimed')

if __name__=='__main__':main()
