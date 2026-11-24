#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent finite toy checks of exact physical obstruction algebra.

The test builds physical two-sheet check matrices directly from B/T, then
exhaustively checks every physical word for all small affine directions.
It never relies on a previously computed APM result or certificate.
"""
import itertools,random, pathlib, tempfile, json, gzip, hashlib
import apm_d14_condition_solver as S
import apm_physical_w8 as P


def physical_rows(model,side,direction):
    n=model['n'];b=model['B'+side]
    t=list(model['T'+side+'0'])
    for i in S.bit_positions(direction):t=[v^w for v,w in zip(t,model['T'+side+'d'][i])]
    return [(v^w)|(w<<n) for v,w in zip(b,t)]+[w|((v^w)<<n) for v,w in zip(b,t)]


def brute_good(model,e):
    n=model['n'];x=physical_rows(model,'X',e);z=physical_rows(model,'Z',e)
    base_x=S.row_basis(x);base_z=S.row_basis(z)
    for v in range(1,1<<(2*n)):
        if v.bit_count()>12:continue
        if (all((r&v).bit_count()%2==0 for r in z) and
            S.reduce(v,base_x)!=0):return False
        if (all((r&v).bit_count()%2==0 for r in x) and
            S.reduce(v,base_z)!=0):return False
    return True


def make_random_data(rng,n,m,s):
    bx=[rng.randrange(1<<n) for _ in range(m)]
    ann_bx=[v for v in range(1<<n) if all((r&v).bit_count()%2==0 for r in bx)]
    bz=[rng.choice(ann_bx) for _ in range(m)]
    ann_bz=[v for v in range(1<<n) if all((r&v).bit_count()%2==0 for r in bz)]
    return {'n':n,'m':m,'s':s,
            'B_X_rows':bx,'B_Z_rows':bz,
            'T_X_0_rows':[rng.choice(ann_bz) for _ in range(m)],
            'T_Z_0_rows':[0]*m,
            'T_X_direction_rows':[[rng.choice(ann_bz) for _ in range(m)] for _ in range(s)],
            'T_Z_direction_rows':[[0]*m for _ in range(s)]}


def test_independent_physical_matrix_vs_affine():
    rng=random.Random(20261103)
    checked=0;valid_directions=0
    for rep in range(14):
        n=rng.randint(3,6);m=rng.randint(1,min(3,n));s=rng.randint(1,3)
        model=S.parse_model(make_random_data(rng,n,m,s))
        catalogs={side:[p for p in range(1,1<<n)
                  if S.matvec(model['colsB']['Z' if side=='X' else 'X'],p)==0]
                  for side in ('X','Z')}
        safe,_,_=S.analyze(model,catalogs,progress_every=0,max_kernel_dim=12)
        symbolic={e for e in range(1<<s) if any(sp.add_many([(1<<i,(e>>i)&1) for i in range(s)])
                                      is not None for sp in safe)}
        physical={e for e in range(1<<s) if model['css_space'].add_many(
                   [(1<<i,(e>>i)&1) for i in range(s)]) is not None and brute_good(model,e)}
        if symbolic!=physical:
            raise AssertionError(('Symbolic/physical mismatch',rep,n,m,s,symbolic,physical))
        checked+=1;valid_directions+=len(physical)
    # A high-rank exact stabilizer model provides a nonempty-safe control case.
    n=4;m=4;s=2
    d={'n':n,'m':m,'s':s,'B_X_rows':[1<<i for i in range(n)],
       'B_Z_rows':[0]*m,'T_X_0_rows':[0]*m,'T_Z_0_rows':[0]*m,
       'T_X_direction_rows':[[0]*m for _ in range(s)],
       'T_Z_direction_rows':[[0]*m for _ in range(s)]}
    model=S.parse_model(d)
    catalogs={side:[p for p in range(1,1<<n)
              if S.matvec(model['colsB']['Z' if side=='X' else 'X'],p)==0]
              for side in ('X','Z')}
    safe,_,_=S.analyze(model,catalogs,progress_every=0,max_kernel_dim=12)
    assert {s.point() for s in safe}=={0} and safe[0].size_log2()==2
    return checked,valid_directions


def test_archive_integrity():
    # Malicious/foreign W8 support archives must fail before running screening.
    with tempfile.TemporaryDirectory(prefix='apm-physical8-test-') as td:
        root=pathlib.Path(td);file=root/'bad.json.gz'
        with gzip.open(file,'wt') as f:json.dump({'P':192,'seed_sha256':'bogus','supports':{}},f)
        (root/'algebraic_w8_report.json').write_text(json.dumps({
            'basis_catalog_complete_through_weight':8,
            'support_archive':'bad.json.gz',
            'support_archive_sha256':'wrong','seed_sha256':'bogus'}))
        try:P._load_archive(root,'algebraic_w8_report.json',(8,),
                  {'a':[1]*6,'b':[0]*6,'c':[1]*6,'d':[0]*6},192,{'n':6})
        except ValueError:pass
        else:raise AssertionError('Foreign or tampered archive accepted')


def main():
    n,good=test_independent_physical_matrix_vs_affine()
    test_archive_integrity()
    print(f'PASS_PHYSICAL_W8: {n} independent affine CSS toy models vs exhaustive physical matrices; '
          f'allowed_good_direction_total={good}; valid high-rank control; bad archive rejected',flush=True)

if __name__=='__main__':main()
