#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fast selftests of P/d generic generation, checkpoint fidelity and safe JSON export."""
import argparse,json,random,tempfile,unittest
from pathlib import Path
import run_apm_seed_to_dabc as G
import kasai_sequential_search as K
import apm_construct as A

class TestGeneralPipeline(unittest.TestCase):
    def test_modular_abc_kernel(self):
        for P in (120,124,128,132,136,140,192):
            for d in (10,12,14):
                with self.subTest(P=P,d=d),tempfile.TemporaryDirectory() as root:
                    args=argparse.Namespace(P=P,d=d,rng_seed=20261107,
                        strategy='balanced',generation_budget=220,
                        draws_per_slope=12,progress=0)
                    st={'P':P,'d':d,'J':3,'L':12,'family':'full_half',
                        'rng_seed':args.rng_seed,'strategy':args.strategy,
                        'draws_per_slope':args.draws_per_slope,
                        'generator_trials':0,'generated':[],'rng_state':None,
                        'last_generation_stats':{}}
                    out=Path(root)
                    z=G.generate_next(st,out,args)
                    self.assertIsNotNone(z, f'P={P} d={d}: generator exhausted test budget')
                    record=G.read_json(out/z['seed_file'])
                    seed=record['seed']
                    self.assertEqual(record['target_distance'],d)
                    self.assertEqual(record['P'],P)
                    self.assertEqual(len(A.choices_from_json(record)[0]),24)
                    self.assertTrue(all(K.commutator(seed,i,j,P)==0 for i,j in K.ACTIVE))
                    self.assertEqual(K.research_checks(seed,P),'ACCEPT')
                    self.assertTrue(record['physical_precheck']['CSS'])
                    self.assertEqual(record['physical_precheck']['n'],12*P)
                    self.assertEqual(G.digest(seed),z['sha256'])
                    st2=G.read_json(out/G.state_filename(P,d))
                    self.assertEqual(G.rng_from_state(st2).random(),G.rng_from_state(st).random())
                    self.assertEqual(G.write_seed_file(out,z),out/z['seed_file'])
    def test_arms_and_distances(self):
        self.assertEqual(G.arm_weights(136,'balanced')[0],('one_mod68',8))
        self.assertEqual(G.arm_weights(140,'balanced')[0],('one_mod7',5))
        for P in (120,124,128,132,136,140,192):
            for arm in ('balanced','diverse','half','quarter','uniform'):
                choices=G.arm_weights(P,arm)
                self.assertTrue(choices)
                a,c=G.multipliers(random.Random(11),P,choices[0][0])
                self.assertTrue(all(__import__('math').gcd(x,P)==1 for x in a+c))
    def test_success_export_and_guard(self):
        with tempfile.TemporaryDirectory() as root:
            r=Path(root);sid='P140_SEED_0001'
            entry={'id':sid,'result_dir':f'runs/{sid}'}
            q=r/'runs'/sid;q.mkdir(parents=True)
            args=argparse.Namespace(P=140,d=14,coefficients_dir=r/'audit_codes')
            G.save_json(q/'GENERAL_STATUS.json',{'status':G.SUCCESS,'certified_lower_bound':14})
            G.save_json(q/'C_independent_audit.json',{'result':'PASS_CONDITIONAL_C_CERTIFICATE_AUDIT',
                'physical_matrix':{'n':1680,'rank_HX':418,'rank_HZ':418,'k':844}})
            g={'a':[1,1,1,1,1,1],'b':[130,72,97,24,78,68],
               'c':[1,71,1,1,1,1],'d':[101,129,31,23,4,119]}
            entry['sha256']=G.digest(g)
            G.save_json(q/'result.json',{'status':'CONSTRUCTED_BY_THEOREM',
                'P':140,'target_distance':14,'seed':g,'direction_mask':0,'improved_coefficients':g})
            path=G.export_coefficients(r,entry,args)
            self.assertTrue(path.exists());doc=G.read_json(path)
            self.assertEqual(list(doc),['P','J','L','a','b','c','d','original_claims'])
            self.assertEqual(doc['original_claims']['k'],844)
            self.assertEqual(path.parent, r/'audit_codes')
            self.assertIn('>=14',doc['original_claims']['d'])
            self.assertEqual(G.export_coefficients(r,entry,args),path)
            G.save_json(q/'GENERAL_STATUS.json',{'status':'PARTIAL_SAFE_TO_RESUME'})
            with self.assertRaises(RuntimeError):G.export_coefficients(r,entry,args)

if __name__=='__main__':unittest.main(verbosity=2)
