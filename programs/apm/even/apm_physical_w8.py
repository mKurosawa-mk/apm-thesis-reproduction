#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V4: necessary physical weight<=12 obstructions from BASE words W2/W4/W6/W8.

Unlike the doubled-W8 capacity diagnostic (physical weight 16), a nonzero
base word p of weight 8 can lift to a non-doubled physical zero syndrome of
weight 8, 10 or 12. The exact symbolic affine obstruction engine checks the
full stabilizer quotient, not just H-orthogonality. Incomplete base words
can prove a *negative*, never a *positive* d>=14 result.

This module consumes ONLY artifacts generated within the current input-locked
run directory. It verifies the complete W8 rooted proof in the W8 stage,
verifies every archive checksum, seed fingerprint, and all base syndromes.
"""
from __future__ import annotations
import gzip,hashlib,json,pathlib,os,tempfile
import apm_d14_condition_solver as S
import apm_kernel_catalog as K

VERSION='APM_PHYSICAL_W8_NEGATIVE_SCREEN_V4_20261103'


def _load_archive(out,report_filename,weight_keys,g,P,model):
    report=json.loads((out/report_filename).read_text(encoding='utf8'))
    expected=max(weight_keys)
    if report.get('basis_catalog_complete_through_weight',0)<expected:
        raise ValueError('A complete lower-weight proof is required: '+report_filename)
    name=report.get('support_archive')
    if not isinstance(name,str) or pathlib.Path(name).name!=name:
        raise ValueError('Unsupported archive path')
    source=out/name
    data=source.read_bytes()
    sha=hashlib.sha256(data).hexdigest()
    if sha!=report.get('support_archive_sha256'):
        raise ValueError('Archive checksum mismatch: '+name)
    # Both SHA conventions have the same value for ASCII coefficient labels.
    if report.get('seed_sha256')!=K.packed_sha(g):
        raise ValueError('Archive does not match the current input seed')
    with gzip.open(source,'rt',encoding='utf8') as f:doc=json.load(f)
    if doc.get('P')!=P or doc.get('seed_sha256')!=K.packed_sha(g):
        raise ValueError('Archive internal seed/P mismatch: '+name)
    res={}
    for side in ('X','Z'):
        supports=doc['supports'][side]
        if isinstance(supports,dict):
            supports=[seq for k in ('W2','W4') for seq in supports.get(k,[])]
        arr=[]; seen=set()
        for seq in supports:
            if len(seq) not in weight_keys or seq!=sorted(set(seq)):
                raise ValueError('Invalid weight or column sequence in '+name)
            if not all(isinstance(j,int) and 0<=j<model['n'] for j in seq):
                raise ValueError('Out-of-range support in '+name)
            v=sum(1<<j for j in seq)
            if v in seen:raise ValueError('Duplicate support in '+name)
            if S.matvec(model['colsB']['Z' if side=='X' else 'X'],v):
                raise ValueError('Non-kernel support in '+name)
            seen.add(v);arr.append(v)
        res[side]=arr
    return res,sha


def run_report(g,P,model,out,*,max_kernel_dim=12,progress_every=30,
               max_supports_per_side=0):
    """Only if constraints cover every allowed direction is NO_GO certified.

    max_supports_per_side=0 means all W<=8. Positive bound means a strict
    prefix of the certified catalog, still sound for NEGATIVE results.
    """
    out=pathlib.Path(out)
    if model['css_space'] is None:
        raise ValueError('CSS space empty; caller already handles this no-go')
    catalogs={'X':[],'Z':[]};hashes={};order=[]
    for name,weights in [('algebraic_w2w4_report.json',(2,4)),
                         ('algebraic_w6_report.json',(6,)),
                         ('algebraic_w8_report.json',(8,))]:
        part,sha=_load_archive(out,name,weights,g,P,model)
        hashes[name]=sha
        for side in ('X','Z'):catalogs[side].extend(part[side])
    counts={}
    for side in ('X','Z'):
        if len(set(catalogs[side]))!=len(catalogs[side]):
            raise ValueError('Duplicate support across weight catalogs')
        catalogs[side].sort(key=lambda v:(v.bit_count(),v))
        counts[side]={'available':len(catalogs[side]),
                      'W8':sum(v.bit_count()==8 for v in catalogs[side])}
        if max_supports_per_side:
            catalogs[side]=catalogs[side][:max_supports_per_side]
        counts[side]['used']=len(catalogs[side])
    conditions=out/'physical_w8_conditions.jsonl'
    with tempfile.NamedTemporaryFile('w',encoding='utf8',dir=out,prefix='.apm-physical-',delete=False) as f:
        tmp=pathlib.Path(f.name)
        try:
            def sink(obj):f.write(json.dumps(obj,sort_keys=True,separators=(',',':'))+'\n')
            safe,stats,_=S.analyze(model,catalogs,max_kernel_dim=max_kernel_dim,
                                    progress_every=progress_every,condition_sink=sink)
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    os.replace(tmp,conditions)
    sha=hashlib.sha256(conditions.read_bytes()).hexdigest()
    return {'generator':VERSION,
            'status':'NO_GO_CERTIFIED' if not safe else 'NOT_EXCLUDED_BY_PARTIAL_PHYSICAL_OBSTACLES',
            'reason':('NONDOUBLED_AND_DOUBLED_W2_TO_W8_COVER_ALL_DIRECTIONS'
                      if not safe else 'W10_W12_BASE_AND_ADDITIONAL_PHYSICAL_OBSTACLES_UNEXAMINED'),
            'scope':'single seed, single P, supplied affine coefficient family, CSS+A30 directions',
            'target_distance':14,'base_catalog_complete_through_weight':8,
            'counts':counts,'processed':stats,'safe_affine_pieces':len(safe),
            'safe_free_dimensions':sorted(set(sp.size_log2() for sp in safe)),
            'safe_sample_direction':safe[0].point() if safe else None,
            'catalog_sha256':hashes,
            'conditions_file':conditions.name,'conditions_sha256':sha,
            'seed_sha256':K.packed_sha(g),
            'limitations':['A nonempty safe set is NOT a positive d>=14 certificate.',
                           'Only base words of weight<=8 were screened; W10/W12 may eliminate more.',
                           'The no-go scope is restricted to the supplied affine coefficient family; it does not cover all APM seeds.',
                           'No completed candidate physical-distance search is performed.']}
