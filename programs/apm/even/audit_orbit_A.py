#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reconstruct every completed root-block orbit; independent replay of shifts."""
from __future__ import annotations
import argparse,json,pathlib,hashlib
import apm_construct as A
import apm_d14_condition_solver as S
import apm_kernel_catalog as K
from apm_orbit_spool import OrbitSpool


def audit(input_path,out):
    data=json.loads(pathlib.Path(input_path).read_text(encoding='utf-8-sig'))
    P,g,dirs,family,config=A.make_spec(data)
    w=max(12,int(data.get('target_distance',14))-2)
    model=S.parse_model(config);cases=K.cases_for_model(model)
    h=P//2; L=model['n']//h; J=model['m']//h
    out=pathlib.Path(out)/'base_kernel'
    sym=json.loads((out/'APM_TRANSLATION_SYMMETRY.json').read_text(encoding='utf8'))
    q=int(sym['period'])
    assert q>0 and h%q==0 and sym['order']==h//q
    assert sym['h']==h and sym['L']==L and sym['J']==J
    assert sym['case_hashes']=={s:cases[s]['hash'] for s in 'XZ'}
    # Derive check shifts from the first column for each side without calling
    # the reduction implementation's certified_translation routine.
    totals={};missing={};sha={}
    for side in 'XZ':
        cols=cases[side]['cols']
        coords=[]
        for r in range(J):
            mask=(1<<h)-1
            table=[]
            for b in range(L):
                row=[]
                for x in range(h):
                    bits=cols[b*h+x]>>(r*h)&mask
                    if bits.bit_count()!=1:raise ValueError('Malformed APM column')
                    row.append(bits.bit_length()-1)
                table.append(row)
            coords.append(table)
        shifts=[(coords[r][0][q%h]-coords[r][0][0])%h for r in range(J)]
        if shifts!=sym['check_shifts'][side]:raise ValueError('Wrong symmetry check shifts')
        if any((coords[r][b][(x+q)%h]-coords[r][b][x])%h!=shifts[r]
               for r in range(J) for b in range(L) for x in range(h)):
            raise ValueError('Symmetry is not an automorphism')
        blocks=[];incomplete=[];finger=hashlib.sha256()
        for b in range(L):
            canonical=range(b*h,b*h+q)
            if not all(K.rooted_path(out,side,root).is_file() for root in canonical):
                # Preserve partial-audit validation, including any present
                # representative even if a preceding representative is absent.
                for root in canonical:
                    path=K.rooted_path(out,side,root)
                    if path.is_file():K.verify_entry(path,side,root,cases[side],w)
                incomplete.append(b)
                continue
            # Independent shift reconstruction; share only the exact scratch
            # storage, never the production transform or its results.
            with OrbitSpool(out,model['n']) as expected:
                for root in canonical:
                    doc=K.verify_entry(K.rooted_path(out,side,root),side,root,cases[side],w)
                    for support in doc['supports']:
                        for i in range(h//q):
                            sequence=tuple(sorted((x//h)*h+((x%h+i*q)%h) for x in support))
                            expected.add(sequence)
                    del doc
                for root in range(b*h,(b+1)*h):
                    path=K.rooted_path(out,side,root)
                    if not path.exists():raise ValueError(f'Missing translation-derived root {side}:{root}')
                    doc=K.verify_entry(path,side,root,cases[side],w)
                    got={expected.encode(s) for s in doc['supports']}
                    del doc
                    if got!=expected.keys(root):raise ValueError(f'Wrong translation orbit {side}:{root}')
                    for key in sorted(got):finger.update(repr(expected.decode(key)).encode())
                    del got
            blocks.append(b)
        totals[side]=blocks;missing[side]=incomplete;sha[side]=finger.hexdigest()
    complete=all(len(totals[s])==L for s in 'XZ')
    result={'result':'PASS_TRANSLATION_ORBIT_REPLAY_ONLY' if complete else 'PASS_PARTIAL_TRANSLATION_ORBIT_REPLAY',
            'P':P,'base_modulus':h,'period':q,'order':h//q,
            'completed_blocks':totals,'incomplete_blocks':missing,
            'roots_replayed':{s:len(totals[s])*h for s in 'XZ'},
            'replayed_support_digest':sha,
            'full_A_W12_complete':complete if w==12 else False,
            'full_A_target_weight_complete':complete,'max_weight':w,
            'not_a_distance_certificate':True,
            'limitations':'Rechecks automorphism and translated supports; canonical DFS completeness and B/C final distance proof are separate obligations.'}
    return result

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input',required=True,type=pathlib.Path)
    ap.add_argument('--out',required=True,type=pathlib.Path)
    args=ap.parse_args()
    report=audit(args.input,args.out)
    target=args.out/'A_orbit_independent_audit.json'
    target.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    print(json.dumps(report,indent=2,ensure_ascii=False))

if __name__=='__main__':main()
