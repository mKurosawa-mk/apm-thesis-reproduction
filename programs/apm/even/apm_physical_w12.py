#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V5 symbolic W<=12 physical *negative-only* obstruction solver.

This module consumes only fresh, verified W<=12 base words, partial or full.
The affine solver checks physical weight <=12, including row-quotient and
non-row projected cases and doubled base words. Incomplete base catalogs may
prove NO_GO when their forbidden loci cover every allowed direction; a
remaining direction is ALWAYS UNDECIDED in this stage.
"""
from __future__ import annotations
import hashlib, json, os, pathlib, tempfile
import apm_base_w12 as BW
import apm_d14_condition_solver as S
import apm_kernel_catalog as K

VERSION='APM_PHYSICAL_W2_TO_W12_NEGATIVE_V5_20261103'


def union_size(spaces,s):
    """Exact counts only for small direction dimension; otherwise no guess."""
    if s>15:return None
    count=0
    for e in range(1<<s):
        tests=[(1<<i,(e>>i)&1) for i in range(s)]
        if any(sp.add_many(tests) is not None for sp in spaces):count+=1
    return count


def run_report(g,P,model,out,*,max_kernel_dim=12,progress_every=0,
               max_supports_per_side=0):
    out=pathlib.Path(out)
    if model['css_space'] is None:
        raise ValueError('No affine CSS directions; must be checked before physical screen')
    base,words=BW.load_checked(g,P,model,out)
    counts={};catalog={}
    for side in ('X','Z'):
        ordered=sorted(words[side],key=lambda v:(v.bit_count(),v))
        use=ordered[:max_supports_per_side] if max_supports_per_side else ordered
        catalog[side]=use
        counts[side]={'available':len(ordered),'used':len(use),
                       'W10_available':sum(v.bit_count()==10 for v in ordered),
                       'W12_available':sum(v.bit_count()==12 for v in ordered),
                       'W10_used':sum(v.bit_count()==10 for v in use),
                       'W12_used':sum(v.bit_count()==12 for v in use)}
    log_path=out/'physical_w12_conditions.jsonl'
    with tempfile.NamedTemporaryFile('w',encoding='utf8',dir=out,prefix='.apm-w12-physical-',delete=False) as f:
        tmp=pathlib.Path(f.name)
        try:
            def sink(obj):f.write(json.dumps(obj,sort_keys=True,separators=(',',':'))+'\n')
            safe,stats,_=S.analyze(model,catalog,max_kernel_dim=max_kernel_dim,
                                    progress_every=progress_every,condition_sink=sink)
        except BaseException:
            f.close();tmp.unlink(missing_ok=True)
            raise
    os.replace(tmp,log_path)
    remaining=union_size(safe,model['s'])
    css_total=union_size([model['css_space']],model['s'])
    result={
        'generator':VERSION,
        'status':'NO_GO_CERTIFIED' if not safe else 'UNDECIDED',
        'reason':('VERIFIED_BASE_W2_TO_W12_PHYSICAL_OBSTACLES_COVER_AFFINE_FAMILY'
                  if not safe else 'PHYSICAL_OBSTACLES_DO_NOT_YET_EXCLUDE_ALL_DIRECTIONS'),
        'basis_catalog_complete_through_weight':base['basis_catalog_complete_through_weight'],
        'root_counts':base['root_counts'],
        'target_distance':14,
        'proof_scope':'Only given seed, P, CSS+A30 affine half-period coefficient family',
        'support_counts':counts,
        'processed':stats,
        'safe_affine_pieces':len(safe),
        'safe_free_dimensions':sorted(set(sp.size_log2() for sp in safe)),
        'css_directions':css_total,
        'remaining_directions_not_excluded':remaining,
        'directions_proven_bad':None if css_total is None or remaining is None else css_total-remaining,
        'sample_unexcluded_direction_not_certified':safe[0].point() if safe else None,
        'conditions_file':log_path.name,
        'conditions_sha256':hashlib.sha256(log_path.read_bytes()).hexdigest(),
        'base_support_archive_sha256':base['support_archive_sha256'],
        'seed_sha256':K.packed_sha(g),
        'limitations':[
            'NO_GO only means no d>=14 coefficient in the supplied affine modification family.',
            'If any root is incomplete, the catalog is partial; unexcluded directions are NOT certified good.',
            'Even a full base W<=12 catalog does not automatically satisfy A/B/C geometric guards.',
            'The screen does not run a physical minimum-distance search.',
            'This stage never emits CONSTRUCTED_BY_THEOREM.'],
    }
    K.atomic_json(out/'physical_w12_report.json',result)
    return result
