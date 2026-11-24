#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression and independent physical witness tests for three existing D theorems."""
import json,pathlib,tempfile,types
import apm_construct as A
import apm_seed_nogo_D as D
import apm_d14_condition_solver as S

def get(name):
    path=pathlib.Path(__file__).resolve().parent/name
    data=json.loads(path.read_text(encoding='utf8'))
    P,g,dirs,fam,config=A.make_spec(data)
    return data,P,g,dirs,config,S.parse_model(config)

def fourfold(indices):
    # Per APM block: q=48 -> P=192 with four sheets.
    return sum(1<<(12*0 + (j//48)*192+(j%48)+48*t) for j in indices for t in range(4))

def test():
    data,P,g,dirs,config,model=get('seed_bad_192.json')
    r=D.run(g,P,config,model,max_pairs=1,max_words=1,max_partner_triplets=1)
    assert r['status']=='NO_GO_CERTIFIED' and r['theorem']=='D2_TWO_STAGE_WEIGHT2',r
    side=r['side']; cap=r['theorem_checks']['D2_'+side]['two_stage_capacity']
    assert len(r['witness_supports_mod48'])==cap+1
    # Independent physical two-sheet check: at every tested ABC/CSS direction,
    # at least one of the listed low-modulus witnesses remains non-row.
    valid_masks=[z for z in range(1<<len(dirs))
                 if z in (0,1,2,3,4,5,6,7,255,1023,2047)
                 and model['css_space'].add_many([(1<<i,(z>>i)&1) for i in range(len(dirs))]) is not None
                 and A.try_seed_valid(A.changed(g,P,dirs,z),P)['ABC']]
    assert valid_masks and 0 in valid_masks
    for z in valid_masks[:4]:
        gz=A.changed(g,P,dirs,z)
        own=A.columns(gz,192,side)
        opposite=A.columns(gz,192,'Z' if side=='X' else 'X')
        rowspace=S.row_basis(A.rows_from_cols(own,576))
        checked=0
        for indices in r['witness_supports_mod48']:
            p=fourfold(indices)
            assert p.bit_count()==8
            assert S.matvec(opposite,p)==0
            if S.reduce(p,rowspace):checked+=1
        assert checked>0,(z,side)
    data,P,g,dirs,config,model=get('example_good_192.json')
    rr=D.run(g,P,config,model)
    assert rr['status']=='UNDECIDED' and rr['reason']=='NOT_EXCLUDED_BY_D1_D2_D3',rr
    assert all(rr['theorem_checks']['D1_'+s]['lambda96_le6_rank']==0 for s in ('X','Z'))
    assert all(rr['theorem_checks']['D3_'+s]['triggered']==False for s in ('X','Z'))
    limited=D.run(g,P,config,model,max_pairs=1)
    assert limited['status']=='UNDECIDED_RESOURCE_LIMIT',limited
    # Upper absorption: no rowspace claims for a nonmember in a toy model.
    b={'BX':[0b0011,0b1100], 'TX0':[0,0], 'TXd':[[0,0]]}
    upper,kdim=D.absorption_upper(b,'X')
    p=0b0101
    assert kdim==0 and S.reduce(p,upper)!=0
    # The standalone integrated CLI must stop in D rather than calculating A.
    with tempfile.TemporaryDirectory() as tmp:
        args=types.SimpleNamespace(stage='seed-nogo',deep_screen=False)
        out=pathlib.Path(tmp)/'run'
        result=A.run(data,out,args)
        assert result['status']=='UNDECIDED' and result['stage']=='D'
        assert (out/'seed_nogo_D_report.json').is_file()
        assert not (out/'algebraic_w2w4_report.json').exists()
    data384,P384,g384,dirs384,conf384,m384=get('example_384.json')
    o=D.run(g384,P384,conf384,m384)
    assert o['status']=='UNDECIDED' and 'SCOPED' in o['reason']
    print('PASS_STAGE_D: existing D1/D2/D3 algebraic checks; physical 4-sheet nonrow witnesses',
          'for',len(valid_masks[:4]),'valid masks; high-rank no-go; undecided good seed;',
          'resource limit; scoped P384; no rooted catalog or direction enumeration in D')
if __name__=='__main__':test()
