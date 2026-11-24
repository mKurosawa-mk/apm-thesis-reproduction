#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Serialization-only integration test: generator output JSON -> independent audit parser.

Synthetic C-status fixture used to exercise the I/O handoff; it is NOT a
proof or an assertion that an actual DABC run certified d>=14.
"""
import argparse
import json
import sys
import tempfile
import unittest
from pathlib import Path

import run_apm_seed_to_dabc as generate
import apm_construct as builder

# This import exists ONLY in a handoff test, never in the independent audit program.
AUDIT_DIR = Path(__file__).resolve().parent.parent / 'audit'
sys.path.insert(0, str(AUDIT_DIR))
import audit_manager as audit
import apm_audit as verifier

class AuditHandoff(unittest.TestCase):
    def test_default_codes_path(self):
        # Audit parses successful exports but does not own their default location.
        expected = Path(generate.__file__).resolve().parent.parent / 'codes'
        self.assertEqual(generate.default_coefficients_dir(), expected)

    def test_serialized_output_is_auditable(self):
        source = json.loads((AUDIT_DIR / 'codes' / 'P140_001_SEED_0001.json').read_text())
        g = {key: source[key] for key in 'abcd'}
        self.assertTrue(builder.try_seed_valid(g, 140)['ABC'])
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            out = tmp / 'generator'
            rdir = out / 'runs' / 'P140_SEED_0001'
            rdir.mkdir(parents=True)
            entry = {'id': 'P140_SEED_0001', 'result_dir': 'runs/P140_SEED_0001', 'sha256': generate.digest(g)}
            # These status records are purposefully fabricated to test format only.
            # They MUST NOT be treated as evidence of a real C certificate.
            generate.save_json(rdir / 'GENERAL_STATUS.json', {
                'status': generate.SUCCESS, 'certified_lower_bound': 14})
            generate.save_json(rdir / 'C_independent_audit.json', {
                'result': 'PASS_CONDITIONAL_C_CERTIFICATE_AUDIT',
                'physical_matrix': {'n': 1680, 'rank_HX': 418, 'rank_HZ': 418, 'k': 844}})
            generate.save_json(rdir / 'result.json', {
                'status': 'CONSTRUCTED_BY_THEOREM', 'P': 140, 'target_distance': 14,
                'seed': g, 'direction_mask': 0, 'improved_coefficients': g})
            args = argparse.Namespace(P=140, d=14, coefficients_dir=tmp / 'audit' / 'codes')
            saved = generate.export_coefficients(out, entry, args)
            self.assertEqual(saved.parent, args.coefficients_dir)
            self.assertTrue(saved.name.startswith('P140_D14_P140_SEED_0001_'))
            parsed = audit.load_code_file(saved)
            self.assertEqual({key: parsed[key] for key in 'abcd'}, g)
            self.assertEqual(parsed['P'], 140)
            # Actual independent reconstruction and CSS/rank check of the output.
            _, mats = 1680, verifier.apm_matrices(g, 140)
            stats = verifier.check_matrices(1680, mats)
            self.assertEqual((stats['rank_HX'], stats['rank_HZ'], stats['k']), (418, 418, 844))
            self.assertTrue(stats['css_orthogonal'])
            # Never export after status reverts to incomplete.
            generate.save_json(rdir / 'GENERAL_STATUS.json', {'status': 'UNDECIDED'})
            with self.assertRaises(RuntimeError):
                generate.export_coefficients(out, entry, args)

if __name__ == '__main__':
    unittest.main(verbosity=2)
