"""Safety / compatibility tests for the weight-16 extension."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import audit
import run_cli
import d16_patterns as d16
from audit_lib import pattern_inventory, verify_vendor, inspect_results


class TestD16Patch(unittest.TestCase):
    def test_teacher_source_unchanged(self):
        verified = verify_vendor()
        self.assertEqual(verified['patterns_girth6.txt'], d16.ORIGINAL_SHA256)

    def test_pinned_generated_w16_catalogue_complete(self):
        p = d16.verify_extended_catalog()
        self.assertEqual(d16.file_sha256(p), d16.EXTENDED_SHA256)
        self.assertEqual(pattern_inventory(p, 16), d16.COUNTS)
        self.assertEqual(sum(d16.COUNTS.values()), 88291)

    def test_d16_lower_uses_original_w14_catalog(self):
        self.assertEqual(d16.catalog_for_max_weight(14), d16.ORIGINAL_CATALOG)
        self.assertEqual(d16.inventory_for_audit(16, False),
                         pattern_inventory(d16.ORIGINAL_CATALOG, 14))
        self.assertNotIn(16, d16.inventory_for_audit(16, False))

    def test_exact_d16_uses_extended_catalog(self):
        self.assertEqual(d16.catalog_for_max_weight(16), d16.EXTENDED_CATALOG)
        self.assertEqual(d16.inventory_for_audit(16, True)[16], 81678)

    def test_reject_unverified_weight(self):
        with self.assertRaisesRegex(ValueError,'UNSUPPORTED_PATTERN_WEIGHT'):
            d16.catalog_for_max_weight(18)

    def test_cli_and_backend_agree_on_target(self):
        a=run_cli.parser().parse_args(['--target','16','--seed','examples/seed_teacher_20260918.json'])
        self.assertEqual(a.target,16)
        self.assertEqual(audit.target_check('16'),16)
        with self.assertRaises(argparse.ArgumentTypeError):
            audit.target_check('18')
        with self.assertRaises(SystemExit):
            run_cli.parser().parse_args(['--target','18'])

    def test_reject_tampered_w16_catalogue(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake=Path(tmp)/'patterns_girth6_w16.txt'
            fake.write_bytes(d16.EXTENDED_CATALOG.read_bytes()[:-1]+b'0')
            with patch.object(d16,'EXTENDED_CATALOG',fake):
                with self.assertRaisesRegex(ValueError,'W16_CATALOG_SHA256_MISMATCH'):
                    d16.verify_extended_catalog()

    def test_reject_missing_w16_catalogue(self):
        with patch.object(d16,'EXTENDED_CATALOG',Path('/nonexistent/d16missing.txt')):
            with self.assertRaisesRegex(ValueError,'W16_CATALOG_MISSING'):
                d16.inventory_for_audit(16,True)

    def test_weight16_exact_phase_passes_pinned_catalog_to_cpp(self):
        """Mock engine completion to exercise routing, not claim a distance proof."""
        from types import SimpleNamespace
        seed = ROOT/'examples'/'seed_teacher_20260918.json'
        with tempfile.TemporaryDirectory() as tempdir:
            out = Path(tempdir)/'out'
            args = SimpleNamespace(out=str(out),seed=str(seed),matrices=None,
                 witnesses=None,n=None,P=192,J=3,L=12,workers=4,
                 target=16,exact=True,budget=10.0,chunk_roots=2304,
                 compiler='',binary=None)
            audit.setup_run(args)
            seen=[]
            def fake_run(exe,source,pattern_path,weight,stabilizers,seconds,log):
                seen.append((weight,Path(pattern_path)))
                return {'exit_code':3,'command':[str(exe),str(source),str(pattern_path),
                    str(weight),str(stabilizers),str(seconds)],
                    'max_weight':weight,'seconds_budget':seconds,'ended_utc':'test'}
            with patch.object(audit,'compile_engine',return_value=(out/'build'/'fake_engine',
                     {'mode':'test_no_engine_execution','engine_binary_sha256':'test'})), \
                 patch.object(audit,'start_engine',side_effect=fake_run), \
                 patch.object(audit,'inspect_chunked_stage',return_value={'status':'PASS_FULL_SEARCH'}), \
                 patch.object(audit,'verify_run',return_value={'status':'MOCK_ONLY'}):
                audit.execute(args,out)
            self.assertIn((14,d16.ORIGINAL_CATALOG),seen)
            self.assertIn((16,d16.EXTENDED_CATALOG),seen)
            meta=json.loads((out/'execution.json').read_text())
            self.assertEqual(meta['sides']['X']['exact']['catalog_sha256'],
                             d16.EXTENDED_SHA256)
            self.assertEqual(meta['pattern_inventory']['16'],81678)

    def test_incomplete_w16_never_claims_pass(self):
        # Exiting 0 after W14 records is not proof of a complete W16 search.
        # No fake matrices needed because incomplete records contain no witness.
        with tempfile.TemporaryDirectory() as tmp:
            rec=Path(tmp)/'records.jsonl'
            log=Path(tmp)/'log.txt'
            inv=d16.COUNTS
            rec.write_text(''.join(json.dumps({
                'weight':w, 'patterns_completed':inv[w], 'nodes':0,
                'embeddings':0, 'filtered':0, 'stabilizers':0,
                'found':False})+'\n' for w in range(4,15,2)),encoding='utf-8')
            log.write_text('TOTAL_SECONDS 0.1\n',encoding='utf-8')
            with self.assertRaises(ValueError):
                inspect_results(rec,log,0,inv,16,{'X':[], 'Z':[]},'X',16)

if __name__ == '__main__':
    unittest.main(verbosity=2)
