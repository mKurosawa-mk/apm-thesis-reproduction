#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent physical-matrix audit of projected-nonrow V4 obstruction loci.

This does not audit row-quotient/doubled branches; those are separately
covered by the finite exact tests. It NEVER claims positive d>=14.
"""
import argparse,collections,hashlib,json,pathlib
import apm_construct as C
import apm_d14_condition_solver as S
import apm_algebraic_w8 as W8
import apm_kernel_catalog as K


def interleaved_index(bit,q,P):
    block,offset=divmod(bit,q)
    return block*P+offset


def to_physical(y,p,P,n):
    q=P//2;phys=0
    for j in S.bit_positions(y):phys|=1<<interleaved_index(j,q,P)
    for j in S.bit_positions(y^p):phys|=1<<(interleaved_index(j,q,P)+q)
    return phys


def audit(data,out,max_directions=0):
    P,g,dirs,fam,config=C.make_spec(data)
    model=S.parse_model(config);out=pathlib.Path(out)
    report=json.loads((out/'physical_w8_report.json').read_text(encoding='utf8'))
    assert report['base_catalog_complete_through_weight']==8
    assert report['seed_sha256']==K.packed_sha(g)
    cond_path=out/report['conditions_file']
    if hashlib.sha256(cond_path.read_bytes()).hexdigest()!=report['conditions_sha256']:
        raise ValueError('Condition log checksum mismatch')
    counts,circuits=W8.collect_w8_circuits(model,out/'w8_base_kernel')
    if counts!={'X':model['n'],'Z':model['n']}:
        raise ValueError('W8 root audit not complete')
    by_direction=collections.defaultdict(list);count=0;unhandled=collections.Counter()
    for line in cond_path.read_text(encoding='utf8').splitlines():
        entry=json.loads(line)
        if entry['type']!='projected_nonrow':
            unhandled[entry['type']]+=1;continue
        side=entry['side'];p=int(entry['p'],16);R=int(entry['R'],16)
        if p.bit_count()>8 or p.bit_count()+2*R.bit_count()>12 or p&R:
            raise ValueError('Out of range base support or projected R')
        if S.matvec(model['colsB']['Z' if side=='X' else 'X'],p):
            raise ValueError('Non-kernel p')
        if S.reduce(p,S.row_basis(model['B'+side]))==0:
            raise ValueError('Projected nonrow locus mislabeled row-quotient')
        eq=entry['forbidden_affine_equations']
        locus=S.Space(model['s']).add_many(eq)
        if locus is None:raise ValueError('Empty forbidden locus in event log')
        for e in range(1<<model['s']):
            if model['css_space'].add_many([(1<<i,(e>>i)&1) for i in range(model['s'])]) is None:
                continue
            if locus.add_many([(1<<i,(e>>i)&1) for i in range(model['s'])]) is not None:
                by_direction[e].append((side,p,R))
        count+=1
    if max_directions and len(by_direction)>max_directions:
        raise ValueError('Audit max_directions too small to independently verify all forbidden assignments')
    tested=0;types=collections.Counter()
    for e,witnesses in sorted(by_direction.items()):
        changed=C.changed(g,P,dirs,e)
        for side in set(q[0] for q in witnesses):
            opp='Z' if side=='X' else 'X'
            opp_cols=C.columns(changed,P,opp)
            own_rows=C.rows_from_cols(C.columns(changed,P,side),3*P)
            own_basis=S.row_basis(own_rows)
            bbar=model['colsB'][opp]
            tcols=list(model['colsT'][opp][0]);
            for i in S.bit_positions(e):tcols=[a^b for a,b in zip(tcols,model['colsT'][opp][i+1])]
            relevant=[(p,R) for sd,p,R in witnesses if sd==side]
            for p,R in relevant:
                support=list(S.bit_positions(p))
                span=S.echelon_with_reps([bbar[j] for j in support],support)
                target=S.matvec(tcols,p)^S.matvec(bbar,R)
                ys,remainder=S.partial_repr(target,span)
                if remainder:raise ValueError('Published forbidden locus lacks a physical lift')
                u=ys^R
                physical=to_physical(u,p,P,model['n'])
                if physical.bit_count()>12:
                    raise ValueError('Physical lift exceeds the 12-window')
                if S.matvec(opp_cols,physical):
                    raise ValueError('Physical H_opp syndrome nonzero')
                if S.reduce(physical,own_basis)==0:
                    raise ValueError('Physical lift is an own-side stabilizer')
                tested+=1;types[side]+=1
    if count!=report.get('processed',{}).get('nonrow_obstructions'):
        raise ValueError('Physical witness record count mismatch')
    return {'result':'PASS_PROJECTED_NONROW_PHYSICAL_WITNESS_AUDIT',
            'root_counts':counts,'X_W8_circuits':len(circuits['X']),
            'Z_W8_circuits':len(circuits['Z']),
            'condition_loci':count,'directions_proven_bad':len(by_direction),
            'individual_physical_witnesses_verified':tested,
            'witnesses_by_side':dict(types),'unhandled_condition_types':dict(unhandled),
            'limitations':'Checks physical matrices for projected-nonrow witnesses only; not a full audit of row-quotient or doubled conditions, nor a positive distance certificate.'}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input',required=True,type=pathlib.Path)
    p.add_argument('--out',required=True,type=pathlib.Path)
    p.add_argument('--max-directions',type=int,default=0)
    a=p.parse_args()
    print(json.dumps(audit(json.loads(a.input.read_text(encoding='utf8')),a.out,a.max_directions),
                     ensure_ascii=False,indent=2),flush=True)

if __name__=='__main__':main()
