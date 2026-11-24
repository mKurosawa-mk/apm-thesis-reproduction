#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage D: rigorous seed no-go from three previously established theorems.

This module never uses W8-W12 rooted catalogs, past computed obstacle lists,
or a search over modification masks. It tests the *specified half-period family*
for J=3,L=12,P=192,target=14. Failing all tests means UNDECIDED.

D1: dim Lambda_{M,<=6}(mod 96)>288-rank(B_M^96).
D2: dim Lambda_{M,<=2}(mod 48)>144-rank(B_M^48)+288-rank(B_M^96).
D3: a nonzero mod-96 logical kernel support of weight <=6 lies outside
    C_M+T_M(0)^T K_M+sum_i Delta_i^T K_M, K_M=ker (B_M^96)^T.

A NO_GO result is strictly about the user's modification family, not all
possible APM coefficient choices or arbitrary P/d values.
"""
from __future__ import annotations
import argparse, collections, hashlib, json, pathlib, time
import apm_d14_condition_solver as S
import apm_algebraic_w2w4 as L
import apm_algebraic_w6 as W6

VERSION='APM_STAGE_D_EXISTING_THREE_THEOREMS_V1_20261103'

def sha(o):
    return hashlib.sha256(json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

def low2_data(g,q):
    # Return exact generating stars, not precomputed seed-specific catalogs.
    import apm_construct as A
    col={side:A.columns(g,q,side) for side in ('X','Z')}
    row={side:A.rows_from_cols(col[side],3*q) for side in ('X','Z')}
    if not A.same_css(col['X'],col['Z'],q):
        raise ValueError('CSS quotient not defined at low modulus')
    record={}; witnesses={}
    for side in ('X','Z'):
        opp='Z' if side=='X' else 'X'
        buckets=collections.defaultdict(list)
        for i,v in enumerate(col[opp]):buckets[v].append(i)
        gen=[(1<<lst[0])^(1<<j) for lst in buckets.values() for j in lst[1:]]
        own=S.row_basis(row[side]);ind=S.row_basis(S.reduce(v,own) for v in gen)
        record[side]={'modulus':q,'rank':len(own),'absorption_capacity':3*q-len(own),
                     'logical_rank_le2':len(ind), 'weight2_generators':len(gen)}
        witnesses[side]=gen
    return record,witnesses

def independent_witnesses(words,own_rows,limit):
    basis=S.row_basis(own_rows); piv={};selected=[]
    for p in sorted(words,key=lambda v:(v.bit_count(),v)):
        v=S.reduce(S.reduce(p,basis),piv)
        if v:
            piv[v.bit_length()-1]=v
            selected.append(list(S.bit_positions(p)))
            if len(selected)>=limit:break
    return selected

def absorption_upper(model,side):
    own=model['B'+side];kernel=S.dependencies(own)
    # A basis for every possible absorption W_M(z), regardless of z.
    candidates=list(own)
    T=[model['T'+side+'0']]+list(model['T'+side+'d'])
    for k in kernel:
        for t in T:candidates.append(S.rowsum(t,k))
    return S.row_basis(candidates),len(kernel)

def run(g,P,config,model,*,max_pairs=3500000,max_words=250000,
        max_partner_triplets=5000000):
    if P!=192 or config.get('J')!=3 or config.get('L')!=12:
        return {'status':'UNDECIDED','reason':'D_THEOREMS_SCOPED_TO_J3_L12_P192',
                'proof_scope':'No inference outside verified double-cover parameter scope'}
    if model['css_space'] is None:
        return {'status':'NO_GO_CERTIFIED','theorem':'D0_CSS_EMPTY',
                'reason':'No CSS-preserving direction in the specified family',
                'scope':'Specified family only'}
    import apm_construct as A
    if not A.try_seed_valid(g,P)['ABC']:
        return {'status':'INVALID_INITIAL_ABC','reason':'Initial seed not ABC-valid'}
    start=time.monotonic()
    doc={'version':VERSION,'status':'UNDECIDED', 'scope':'J=3,L=12,P=192; supplied half-period modification family; target d>=14',
         'input_seed_sha256':sha(g),'family_sha256':sha(config.get('directions')),
         'proof_inputs_recomputed':True,'no_old_catalogs_used':True,
         'root_search_performed':False,'direction_enumeration_performed':False,
         'test_order':['D2_TWO_STAGE_WEIGHT2','D1_ONE_STAGE_LE6','D3_UNABSORBABLE_LE6'],
         'theorem_checks':{},'limitations':['UNDECIDED never means improvement possible',
          'NO_GO is limited to the supplied modification family and specified parameter scope']}
    try:
        q96,w96_2=low2_data(g,96)
        q48,w48_2=low2_data(g,48)
    except ValueError as e:
        doc.update(status='UNDECIDED',reason='LOW_MODULUS_CSS_NOT_VERIFIED',detail=str(e))
        return doc
    doc['ranks']={'mod96':q96,'mod48':q48}
    # D2 is prioritized: the necessary base information is only weight-2.
    for side in ('X','Z'):
        rank=q48[side]['logical_rank_le2']; capacity=q48[side]['absorption_capacity']+q96[side]['absorption_capacity']
        doc['theorem_checks']['D2_'+side]={'lambda48_le2_rank':rank,'two_stage_capacity':capacity,'triggered':rank>capacity}
        if rank>capacity:
            doc.update(status='NO_GO_CERTIFIED',theorem='D2_TWO_STAGE_WEIGHT2',side=side,
                       reason='TWO_STAGE_ABSORPTION_CAPACITY_EXCEEDED',
                       certified_upper_bound_d=8,
                       witness_supports_mod48=independent_witnesses(w48_2[side],
                          A.rows_from_cols(A.columns(g,48,side),144),capacity+1),
                       elapsed_seconds=round(time.monotonic()-start,3))
            return doc
    # Additional one-stage W2 capacity comparison: a strict subcase of D1.
    for side in ('X','Z'):
        rank=q96[side]['logical_rank_le2'];cap=q96[side]['absorption_capacity']
        if rank>cap:
            doc.update(status='NO_GO_CERTIFIED',theorem='D1_ONE_STAGE_LE2',side=side,
                       reason='ONE_STAGE_ABSORPTION_CAPACITY_EXCEEDED',certified_upper_bound_d=4,
                       witness_supports_mod96=independent_witnesses(w96_2[side],model['B'+side],cap+1),
                       elapsed_seconds=round(time.monotonic()-start,3))
            return doc
    # Exact weight <=6 base words, regenerated from this seed. No W8-W12 roots.
    try:
        records24,words24=L.run(g,P,model,max_pairs=max_pairs,max_words=max_words)
        records6,words6=W6.run(g,P,model,max_pairs=max_pairs,max_words=max_words,
                              max_partner_triplets=max_partner_triplets)
    except (L.ResourceLimit,W6.ResourceLimit,MemoryError) as exc:
        doc.update(status='UNDECIDED_RESOURCE_LIMIT',reason='COMPLETE_BASE_LE6_NOT_AVAILABLE',detail=str(exc),
                   elapsed_seconds=round(time.monotonic()-start,3))
        return doc
    allwords={side:sorted(set(words24[side]+words6[side])) for side in ('X','Z')}
    for side in ('X','Z'):
        own=model['B'+side];opp='Z' if side=='X' else 'X'
        if any(p.bit_count()>6 or S.matvec(model['colsB'][opp],p) for p in allwords[side]):
            raise AssertionError('Unverified base kernel candidate')
        rank=L.quotient_rank(allwords[side],own)
        cap=q96[side]['absorption_capacity']
        doc['theorem_checks']['D1_'+side]={'lambda96_le6_rank':rank,'one_stage_capacity':cap,
            'W2W4_count':len(words24[side]),'W6_count':len(words6[side]),'triggered':rank>cap}
        if rank>cap:
            doc.update(status='NO_GO_CERTIFIED',theorem='D1_ONE_STAGE_LE6',side=side,
                       reason='ONE_STAGE_ABSORPTION_CAPACITY_EXCEEDED',certified_upper_bound_d=12,
                       witness_supports_mod96=independent_witnesses(allwords[side],own,cap+1),
                       elapsed_seconds=round(time.monotonic()-start,3))
            return doc
    # D3: one invariant subspace upper-bounds W_M(z) simultaneously for ALL z.
    for side in ('X','Z'):
        upper,kerdim=absorption_upper(model,side)
        witness=next((p for p in allwords[side] if S.reduce(p,upper)!=0),None)
        doc['theorem_checks']['D3_'+side]={'upper_absorption_span_rank':len(upper),
            'dependency_dimension':kerdim,'checked_weight_le6_supports':len(allwords[side]),
            'triggered':witness is not None}
        if witness is not None:
            # This witness is still a base logical and cannot be a rowspace element.
            assert S.reduce(witness,S.row_basis(model['B'+side])) !=0
            doc.update(status='NO_GO_CERTIFIED',theorem='D3_UNABSORBABLE_LOW_WEIGHT_CLASS',side=side,
                       reason='LOW_WEIGHT_CLASS_OUTSIDE_ALL_DIRECTION_ABSORPTION_SUPERSPACE',
                       certified_upper_bound_d=2*witness.bit_count(),
                       witness_support_mod96=list(S.bit_positions(witness)),
                       elapsed_seconds=round(time.monotonic()-start,3))
            return doc
    doc.update(reason='NOT_EXCLUDED_BY_D1_D2_D3',elapsed_seconds=round(time.monotonic()-start,3))
    return doc

def main():
    import apm_construct as A
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=pathlib.Path,required=True)
    parser.add_argument('--out',type=pathlib.Path,required=True)
    parser.add_argument('--max-pairs',type=int,default=3500000)
    parser.add_argument('--max-words',type=int,default=250000)
    parser.add_argument('--max-partner-triplets',type=int,default=5000000)
    args=parser.parse_args()
    data=json.loads(args.input.read_text(encoding='utf-8-sig'))
    P,g,dirs,family,config=A.make_spec(data)
    if P==192 and not A.try_seed_valid(g,P)['ABC']:
        result={'status':'INVALID_INITIAL_ABC','reason':'Input initial seed fails ABC conditions'}
    else:
        model=S.parse_model(config)
        result=run(g,P,config,model,max_pairs=args.max_pairs,max_words=args.max_words,
                   max_partner_triplets=args.max_partner_triplets)
    result['input_sha256']=sha({'seed':g,'P':P,'directions':dirs,'target_distance':data.get('target_distance',14)})
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('STATUS='+result['status'])
    print('THEOREM='+str(result.get('theorem','NONE')))
    print('REPORT='+str(args.out))
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
