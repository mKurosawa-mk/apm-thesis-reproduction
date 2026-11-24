#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Launcher invariants: input normalization, namespace isolation, fail-closed A, D no-go.

This smoke suite intentionally does NOT claim a fresh d>=14 construction; the
complete P192 root catalog takes substantial compute on the research PC.
"""
import argparse,json,pathlib,subprocess,sys,tempfile,math
import apm_construct as A
import run_general_seed as G

HERE=pathlib.Path(__file__).parent


def ns(**kwargs):
    return argparse.Namespace(J=None,L=None,P=None,family=None,**kwargs)

def main():
    bare=G.load_and_normalize(HERE/'seed_example.json',ns())
    assert bare['J']==3 and bare['L']==12 and bare['P']==192
    assert bare['modification_family']=='full_half'
    P,g,ds,kind,cfg=A.make_spec(bare)
    assert len(ds)==24 and kind=='full_half'
    raw=G.load_and_normalize(HERE/'known_d14_reachable_family.json',ns())
    assert raw['modification_family']=='custom_half' and len(A.make_spec(raw)[2])==3
    with tempfile.TemporaryDirectory(prefix='apm-general-test-') as tmp:
        tmp=pathlib.Path(tmp)
        proc=subprocess.run([sys.executable,str(HERE/'run_general_seed.py'),
             '--input',str(HERE/'seed_bad_192.json'), '--out',str(tmp/'nogo'),
             '--workers','1','--root-batch','1','--max-rounds','1'],
             stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8')
        doc=json.loads((tmp/'nogo'/'GENERAL_STATUS.json').read_text(encoding='utf8'))
        assert proc.returncode==0 and doc['status']=='PROVEN_NO_SOLUTION_IN_SPECIFIED_FAMILY',proc.stdout
        print('PASS_GENERAL_D_PROVEN_NOGO (fresh no-go on example seed)')
        proc=subprocess.run([sys.executable,str(HERE/'run_general_seed.py'),
             '--input',str(HERE/'seed_example.json'), '--out',str(tmp/'partial'),
             '--workers','1','--root-batch','1','--node-limit','200',
             '--seconds-limit','1','--max-rounds','1'],
             stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8')
        doc=json.loads((tmp/'partial'/'GENERAL_STATUS.json').read_text(encoding='utf8'))
        assert proc.returncode==0 and doc['status']=='PARTIAL_SAFE_TO_RESUME' and not doc['positive_certificate'],proc.stdout
        assert (tmp/'partial'/'base_kernel'/'APM_TRANSLATION_SYMMETRY.json').is_file()
        print('PASS_GENERAL_A_PARTIAL_FAIL_CLOSED (new input, no computed catalogs reused)')
        proc=subprocess.run([sys.executable,str(HERE/'run_general_seed.py'),
             '--input',str(HERE/'seed_bad_192.json'), '--out',str(tmp/'partial'),
             '--workers','1','--root-batch','1','--node-limit','100',
             '--seconds-limit','1','--max-rounds','1'],
             stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8')
        assert proc.returncode!=0 and 'DIFFERENT seed or family' in proc.stdout
        print('PASS_GENERAL_CROSS_SEED_CHECKPOINT_REJECT')
        seed={k:([5,7,11,13,17,19] if k in 'ac' else [1,2,3,4,5,6]) for k in 'abcd'}
        # At least one A30 condition is not divisible by 96.
        sp=tmp/'arbitrary_seed.json';sp.write_text(json.dumps(seed),encoding='utf8')
        proc=subprocess.run([sys.executable,str(HERE/'run_general_seed.py'),
             '--input',str(sp),'--out',str(tmp/'random'), '--max-rounds','1'],
             stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8')
        doc=json.loads((tmp/'random'/'GENERAL_STATUS.json').read_text(encoding='utf8'))
        assert doc['status']=='NO_VALID_A30_IN_SPECIFIED_FAMILY' and not doc['positive_certificate'],proc.stdout
        print('PASS_GENERAL_ARBITRARY_SEED_SCOPE_A30_REJECTION')
    print('PASS_GENERAL_SEED_LAUNCHER_SMOKE (NOT a fresh full distance certificate)')

if __name__=='__main__': main()
