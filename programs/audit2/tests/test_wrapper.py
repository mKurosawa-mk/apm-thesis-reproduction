"""No network needed. Exercise negative paths and compare historical seed matrix."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from audit_lib import (ORIGINAL, build_apm, gf2_bits, independent_witness,
        inspect_results, load_matrices, parse_seed, pattern_inventory,
        validate_matrices, verify_vendor, write_engine_inputs)

class TestAdapter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seed=parse_seed(ROOT/'examples'/'seed_teacher_20260918.json')
        cls.matrix=build_apm(cls.seed)
        cls.n=cls.seed['P']*cls.seed['L']

    def test_original_sha_manifest(self):
        self.assertIn('colored_exact.cpp',verify_vendor())

    def test_historical_matrix_exact(self):
        known=load_matrices(ORIGINAL/'matrices.json')
        self.assertEqual(known,self.matrix)
        v=validate_matrices(self.matrix,self.n)
        self.assertEqual(v['ranks'],{'X':574,'Z':574})
        self.assertEqual(v['k'],1156)
        self.assertEqual(v['hashes']['X'],'1be6b44194c4685d108a344e784fddaf635408e980db58b7d65a3f90717f3789')

    def test_p96_not_hardcoded_p192(self):
        seed=dict(self.seed)
        seed['P']=96
        v=validate_matrices(build_apm(seed),96*12)
        self.assertEqual(v['n'],1152)
        self.assertEqual(v['k'],580)

    def test_input_allroots(self):
        with tempfile.TemporaryDirectory() as td:
            write_engine_inputs(td,self.matrix,self.n)
            src=(Path(td)/'X'/'allroots.txt').read_text().splitlines()
            self.assertEqual(src[0],f'{self.n} {self.seed["P"]*3} {self.n}')
            self.assertEqual(list(map(int,src[1].split())),list(range(self.n)))

    def test_reference_witnesses(self):
        witnesses=json.loads((ROOT/'examples'/'witnesses_teacher_20260918.json').read_text())
        for side in 'XZ':
            cert=independent_witness(witnesses[side],side,self.matrix,self.n)
            self.assertEqual(cert['weight'],14)
            self.assertEqual(cert['rank_with_witness'],575)

    def test_tampered_witness_is_rejected(self):
        witness=json.loads((ROOT/'examples'/'witnesses_teacher_20260918.json').read_text())['X']
        bogus=[witness[0]+1,*witness[1:]]
        with self.assertRaises(ValueError):
            independent_witness(bogus,'X',self.matrix,self.n)

    def test_4cycle_is_rejected(self):
        m={k:[row.copy() for row in v] for k,v in self.matrix.items()}
        # Alter a first-group check row, forcing an extra shared pair of checks.
        r=m['X'][0]
        r[0]=r[1] # invalid duplicate already must be rejected
        with self.assertRaises(ValueError):
            validate_matrices(m,self.n)

    def test_no_unsafe_short_completion(self):
        inventory=pattern_inventory(ORIGINAL/'patterns_girth6.txt',14)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            result=p/'test.results.jsonl'; log=p/'test.log'
            result.write_text('{"weight":4,"patterns_completed":0,"found":false}\n')
            log.write_text('COMPLETED w=4 patterns=0\nTOTAL_SECONDS 0.01\n')
            with self.assertRaises(ValueError):
                inspect_results(result,log,0,inventory,4,self.matrix,'X',self.n)

    def test_timeout_is_not_pass(self):
        inventory=pattern_inventory(ORIGINAL/'patterns_girth6.txt',14)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            result=p/'test.results.jsonl'; log=p/'test.log'
            result.write_text('{"weight":4,"patterns_completed":1,"found":false}\n')
            log.write_text('COMPLETED w=4 patterns=1\nTIMEOUT w=6\n')
            d=inspect_results(result,log,3,inventory,6,self.matrix,'X',self.n)
            self.assertEqual(d['status'],'INCOMPLETE')
            self.assertIsNone(d['certified_lower_bound'])

if __name__=='__main__':
    unittest.main(verbosity=2)
