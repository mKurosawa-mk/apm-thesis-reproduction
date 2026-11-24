#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Integrity/syndrome/quotient audit of a SAME-INPUT, full W8 run.

This does not use saved W8 results to CONSTRUCT another seed. It verifies
run-specific artifacts against freshly reconstructed APM matrices. Exhaustive
completeness is conditional on the rooted algorithm's mathematical theorem.
"""
import argparse, gzip, hashlib, json, pathlib, sys
import apm_construct as C
import apm_d14_condition_solver as S
import apm_kernel_catalog as K
import apm_algebraic_w2w4 as L
import apm_algebraic_w8 as W8


def audit(input_file,out):
    input_file=pathlib.Path(input_file);out=pathlib.Path(out)
    data=json.loads(input_file.read_text(encoding='utf-8-sig'))
    P,g,dirs,family,config=C.make_spec(data)
    model=S.parse_model(config)
    identity={'version':C.VERSION,'config':config,'target_distance':14}
    h=C.digest(identity)
    manifest=out/'INPUT_SHA256.txt'
    if not manifest.exists() or manifest.read_text().strip()!=h:
        raise ValueError('W8 audit input identity mismatch')
    rp=out/'algebraic_w8_report.json'
    report=json.loads(rp.read_text())
    if report['basis_catalog_complete_through_weight']!=8 or report['status']!='NOT_EXCLUDED_BY_W2W4W6W8':
        raise ValueError('W8 catalog was not certified complete')
    counts,circuits=W8.collect_w8_circuits(model,out/'w8_base_kernel')
    if counts!={'X':model['n'],'Z':model['n']}:
        raise ValueError('Incomplete rooted W8 audit catalog')
    path=out/report['support_archive']
    if hashlib.sha256(path.read_bytes()).hexdigest()!=report['support_archive_sha256']:
        raise ValueError('W8 archive SHA256 mismatch')
    with gzip.open(path,'rt',encoding='utf8') as f:stored=json.load(f)
    if stored['seed_sha256']!=K.packed_sha(g) or stored['base_modulus']!=P//2:
        raise ValueError('W8 archive foreign seed or wrong modulus')
    detail={}
    for side in ('X','Z'):
        array=stored['supports'][side]
        words=[sum(1<<int(j) for j in v) for v in array]
        if len(words)!=len(set(words)) or any(len(v)!=8 or len(set(v))!=8 for v in array):
            raise ValueError('W8 archive contains invalid/duplicate supports')
        opp='Z' if side=='X' else 'X'
        if any(S.matvec(model['colsB'][opp],w)!=0 for w in words):
            raise ValueError('W8 archive nonzero syndrome')
        expected=report['records'][side]
        rank=L.quotient_rank(words,model['B'+side])
        cap=model['m']-len(S.row_basis(model['B'+side]))
        if (len(words),rank,cap)!=(expected['W8_count'],expected['W8_quotient_rank'],expected['absorption_capacity']):
            raise ValueError('W8 archive quotient rank/count/capacity differs from report')
        if not set(circuits[side]).issubset(set(words)):
            raise ValueError('Rooted W8 circuit absent from archived full catalog')
        detail[side]={'W8_count':len(words),'quotient_rank':rank,
                      'absorption_capacity':cap,'roots_verified':counts[side],
                      'certified_general_upper_bound_d':16 if rank>cap else None}
    return {'result':'PASS_SCOPE_W8_AUDIT_ONLY','input_sha256':h,
            'scope':'Complete base W8 from verified root artifacts; NOT a d>=14 certificate',
            'W8_records':detail,'archive_sha256':report['support_archive_sha256']}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',required=True,type=pathlib.Path)
    p.add_argument('--out',required=True,type=pathlib.Path)
    a=p.parse_args()
    try:r=audit(a.input,a.out)
    except Exception as exc:
        print('FAIL_W8_AUDIT='+str(exc),file=sys.stderr);sys.exit(1)
    print(json.dumps(r,indent=2,ensure_ascii=False))

if __name__=='__main__':main()
