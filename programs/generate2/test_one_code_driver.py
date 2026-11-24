#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Control-flow tests. Synthetic statuses test stop/retry semantics, NOT distances."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run_apm_seed_to_dabc as G

class OneCodeDriverTest(unittest.TestCase):
    def run_scenario(self, outcomes, max_seeds):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/'out'
            codes=Path(td)/'codes'
            emitted=[]
            generated=[]
            def fake_generate(state, output, args):
                n=len(state['generated'])+1
                sid=f'P132_SEED_{n:04d}'
                g={'a':[1]*6,'b':[n]*6,'c':[1]*6,'d':[n]*6}
                doc={'seed':g}
                entry={'id':sid,'seed_file':f'generated/{sid}.json',
                       'seed_data':doc,'sha256':G.digest(g),
                       'arm':'test','trial':n,'result_dir':f'runs/{sid}'}
                state['generated'].append(entry)
                G.save_json(output/G.state_filename(args.P,args.d),state)
                generated.append(sid)
                return entry
            def fake_run(cmd,logpath):
                idx=len([e for e in generated if (out/'runs'/e/'GENERAL_STATUS.json').exists()])
                result=outcomes[idx]
                rdir=logpath.parent
                G.save_json(rdir/'GENERAL_STATUS.json',{
                    'status':result,
                    'certified_lower_bound': 12 if result==G.SUCCESS else None})
                return 0 if result in G.TERMINAL_NEG or result==G.SUCCESS else 4
            def fake_export(output,entry,args):
                st=G.read_json(output/entry['result_dir']/'GENERAL_STATUS.json')
                assert st['status']==G.SUCCESS and st['certified_lower_bound']==args.d
                path=codes/(entry['id']+'.json')
                G.save_json(path,{'P':args.P,'d':args.d})
                emitted.append(path)
                return path
            with (patch.object(G,'generate_next',side_effect=fake_generate),
                  patch.object(G,'append_log_and_run',side_effect=fake_run),
                  patch.object(G,'export_coefficients',side_effect=fake_export),
                  contextlib.redirect_stdout(io.StringIO())):
                ret=G.main(['--P','132','--d','12','--a-engine','okada',
                            '--out',str(out),'--coefficients-dir',str(codes),
                            '--max-seeds',str(max_seeds), '--workers','8'])
            return ret, generated, emitted

    def test_default_coefficient_destination_is_sibling_codes(self):
        # Even if sibling audit/audit_manager.py exists, use main_algs/codes.
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/'main_algs'
            (root/'generate2').mkdir(parents=True)
            (root/'audit').mkdir()
            (root/'audit'/'audit_manager.py').write_text('# stub', encoding='utf-8')
            with patch.object(G,'__file__',str(root/'generate2'/'run_apm_seed_to_dabc.py')):
                self.assertEqual(G.default_coefficients_dir(), root/'codes')

    def test_unlimited_stops_on_third_first_success(self):
        r, generated, output=self.run_scenario(
            ['PROVEN_NO_SOLUTION_IN_SPECIFIED_FAMILY',
             'PROVEN_NO_SOLUTION_IN_SPECIFIED_FAMILY',G.SUCCESS,G.SUCCESS],0)
        self.assertEqual(r,0)
        self.assertEqual(len(generated),3)
        self.assertEqual(len(output),1)
        self.assertEqual(output[0].name,'P132_SEED_0003.json')

    def test_finite_limit_does_not_export_unsuccessful(self):
        r, generated, output=self.run_scenario(
            ['PROVEN_NO_SOLUTION_IN_SPECIFIED_FAMILY']*3,2)
        self.assertEqual(r,2)
        self.assertEqual(len(generated),2)
        self.assertEqual(len(output),0)

    def test_incomplete_does_not_skip_seed(self):
        r, generated, output=self.run_scenario(['UNDECIDED',G.SUCCESS],0)
        self.assertEqual(r,4)
        self.assertEqual(len(generated),1)
        self.assertEqual(len(output),0)

if __name__=='__main__':
    unittest.main(verbosity=2)
