"""Tests for run.ps1 adapter without requiring PowerShell in CI/Linux."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import run_cli

REFERENCE = ROOT/'examples'/'seed_teacher_20260918.json'

class TestRunCli(unittest.TestCase):
    def args(self, *args):
        return run_cli.parser().parse_args(args or ('--P','192','--workers','8'))

    def test_accepted_minimal_flags(self):
        a=self.args('-P','140','-workers','16')
        self.assertEqual((a.P,a.workers,a.target), (140,16,14))

    def test_validation_of_matching_seed(self):
        run_cli.validate_seed_for_P(REFERENCE,192,3,12)

    def test_refuse_wrong_modulus_for_same_seed(self):
        with self.assertRaisesRegex(ValueError,'INPUT_PARAMETER_MISMATCH'):
            run_cli.validate_seed_for_P(REFERENCE,140,3,12)

    def test_refuse_wrong_l(self):
        with self.assertRaisesRegex(ValueError,'INPUT_PARAMETER_MISMATCH'):
            run_cli.validate_seed_for_P(REFERENCE,192,3,14)

    def test_refuse_missing_auto_input(self):
        with self.assertRaisesRegex(ValueError,'NO_INPUT'):
            run_cli.resolve_inputs(self.args('--P','140'))

    def test_resolve_explicit_seed(self):
        seed,matrix=run_cli.resolve_inputs(self.args('--P','192','--seed','examples/seed_teacher_20260918.json'))
        self.assertEqual(seed,REFERENCE)
        self.assertIsNone(matrix)

    def test_refuse_conflicting_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'wrong.json'
            obj=json.loads(REFERENCE.read_text())
            obj['P']=140
            path.write_text(json.dumps(obj),encoding='utf8')
            with self.assertRaisesRegex(ValueError,'INPUT_PARAMETER_MISMATCH'):
                run_cli.validate_seed_for_P(path,192,3,12)

    def test_conflicting_matrices_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'wrong.json'
            path.write_text('{"X":[[]],"Z":[[]]}')
            with self.assertRaisesRegex(ValueError,'INPUT_PARAMETER_MISMATCH'):
                run_cli.validate_matrices_for_P(path,192,3,12)

    def test_cli_delegates_and_uses_n(self):
        a=self.args('--P','192','--workers','4','--matrices','examples/../vendor/kurosawa_p192_distance_20260918/matrices.json')
        out=ROOT/'runs'/'test_only'
        with self.assertRaises(ValueError):
            # Teacher's matrices are available but this only inspects the output command.
            a.P=140
            run_cli.resolve_inputs(a)
        a.P=192
        s,m=run_cli.resolve_inputs(a)
        cmd=run_cli.build_command(a,s,m,out)
        self.assertEqual(cmd[cmd.index('--n')+1], '2304')
        self.assertEqual(cmd[cmd.index('--workers')+1], '4')

    def test_missing_auto_file_produces_code3_without_audit(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(run_cli.main(['-P','140','-workers','8']),3)

if __name__=='__main__': unittest.main()
