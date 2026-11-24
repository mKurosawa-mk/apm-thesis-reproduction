#!/usr/bin/env python3
"""Regression: Windows CRLF graph must be canonicalized, never trust changed graphs."""
import hashlib
import json
import tempfile
from pathlib import Path
import apm_d14_condition_solver as S
import apm_kernel_catalog as K
import apm_orbit_catalog as O
import apm_okada_A_adapter as A

def main():
    raw=json.loads((Path(__file__).parent/'example_384.json').read_text(encoding='utf8'))
    model=S.parse_model(raw)
    cases=K.cases_for_model(model)
    sym=O.certified_translation(model,cases)
    with tempfile.TemporaryDirectory(prefix='okada_graph_newline_') as folder:
        base=Path(folder)
        for side in 'XZ':
            graph,digest,roots=A.make_graph(cases[side],sym,side,base)
            original=graph.read_bytes()
            assert original.endswith(b'\n') and b'\r\n' not in original
            assert hashlib.sha256(original).hexdigest()==digest
            # Simulate graph previously created by pathlib.write_text on Windows
            graph.write_bytes(original.replace(b'\n',b'\r\n'))
            graph2,digest2,roots2=A.make_graph(cases[side],sym,side,base)
            assert graph2==graph and digest2==digest and roots2==roots
            assert graph.read_bytes()==original
            # Subsequent replay must also find the exact same bytes
            A.make_graph(cases[side],sym,side,base)
            # A real graph change must not be treated as line ending repair.
            tampered=bytearray(original)
            tampered[0]=ord('9') if tampered[0]!=ord('9') else ord('8')
            graph.write_bytes(tampered)
            try:
                A.make_graph(cases[side],sym,side,base)
            except ValueError as exc:
                assert 'Base graph changed' in str(exc)
            else:
                raise AssertionError('Semantically changed graph was accepted')
        print('PASS_OKADA_GRAPH_NEWLINE_FIX: P384 X/Z CRLF repair, LF stability, tamper reject')
if __name__=='__main__':main()
