#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Source-recomputed smoke tests for known d>=14 example: no old proof reused."""
from __future__ import annotations
import json,pathlib,tempfile
import apm_construct as A
import apm_d14_condition_solver as S
import apm_seed_nogo_D as D
from verify_C_independent import verify,matrix_audit,in_affine,conditions_audit

def main():
    folder=pathlib.Path(__file__).parent
    good=json.loads((folder/'known_d14_identity.json').read_text())
    original=json.loads((folder/'known_d14_reachable_family.json').read_text())
    # Target coefficients are only fixture inputs; NO old catalogs/safe masks are imported.
    pg,gg,dg,fg,cg=A.make_spec(good)
    pb,gb,db,fb,cb=A.make_spec(original)
    assert A.try_seed_valid(gg,pg)['ABC']
    assert A.changed(gb,pb,db,7)==gg, 'Known successful candidate must be reachable from original seed in custom family'
    assert A.try_seed_valid(A.changed(gb,pb,db,7),pb)['ABC']
    for obj in (good,original):
        p,g,ds,fam,config=A.make_spec(obj)
        d=D.run(g,p,config,S.parse_model(config))
        assert d['status']=='UNDECIDED',d
        print('PASS_D',fam,'independent low-mod theorem checks, no roots or historical catalogs')
    phys=matrix_audit(gg,pg)
    assert phys=={'n':2304,'rank_HX':574,'rank_HZ':574,'k':1156,
                  'CSS':True,'no_four_cycle_X':True,'no_four_cycle_Z':True},phys
    print('PASS_MATRICES',json.dumps(phys))
    # Independently replay explicit affine obstacle conditions at the chosen mask.
    with tempfile.TemporaryDirectory(prefix='apm-c-conditions-') as td:
        path=pathlib.Path(td)/'conditions.jsonl'
        records=[{'type':'doubled','require_one_of_stabilizer_loci':[[[1,0]]]},
                 {'type':'projected_nonrow','forbidden_affine_equations':[[1,1]]},
                 {'type':'row_quotient','zero_syndrome_locus':[[1,0]],
                  'stabilizer_union_loci':[[[1,0]]]}]
        path.write_text('\n'.join(json.dumps(x) for x in records)+'\n',encoding='utf8')
        assert conditions_audit(path,0)=={'doubled':1,'projected_nonrow':1,'row_quotient':1}
        records[1]['forbidden_affine_equations']=[[1,0]]
        path.write_text('\n'.join(json.dumps(x) for x in records)+'\n',encoding='utf8')
        try:conditions_audit(path,0)
        except ValueError as e:assert 'NONROW' in str(e)
        else:raise AssertionError('C accepted violated nonrow obstacle')
        print('PASS_C_CONDITION_REPLAY and tamper rejection')
    with tempfile.TemporaryDirectory(prefix='apm-dabc-test-') as tmp:
        out=pathlib.Path(tmp)
        # A has not been completed; even an externally successful coefficient cannot yield PASS_C.
        args=type('Args',(),{'stage':'construct','low_max_pairs':3500000,'low_max_words':250000,
             'low_max_kernel_dim':12,'low_max_affine_pieces':200000,'w6_max_pairs':3500000,
             'w6_max_words':250000,'w6_max_partner_triplets':5000000,'w6_max_affine_witnesses':2000,
             'deep_screen':False,'root_count':1,'start_root':0,'node_limit':2000,
             'seconds_limit':2,'workers':2,'progress_every':0})()
        r=A.run(good,out,args)
        assert r['status']=='UNDECIDED' and r['stage']=='A',r
        try:verify(folder/'known_d14_identity.json',out)
        except ValueError as e:assert 'NO_POSITIVE_CANDIDATE' in str(e),str(e)
        else:raise AssertionError('C accepted an incomplete A')
        print('PASS_FAIL_CLOSED incomplete W12 -> UNDECIDED, no positive C')
    print('PASS_DABC_INTEGRATION_SMOKE_SCOPE (not a d>=14 certificate)')

if __name__=='__main__':main()
