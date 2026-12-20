#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage D: rigorous seed no-go from three previously established theorems.

General J=3,L=12, even P, half-period family only; D2 requires 4|P.
Let h=P/2, t=P/4. Repetition from modulus h to P induces a map
on CSS logical quotients, with kernel dimension at most 3h-rank(B_h).
For t -> h -> P the kernel dimension is at most the sum of the two
bounds. The common absorption superspace is Row(B_h)+sum T_i^T ker(B_h^T).
Only witnesses of physical weight strictly below the target may reject.
No direction enumeration or W8+ root search is used. Non-exclusion is
never a positive certificate.
"""
from __future__ import annotations
import argparse, collections, hashlib, json, pathlib, time
import apm_d14_condition_solver as S
import apm_algebraic_w2w4 as L
import apm_algebraic_w6 as W6

VERSION='APM_STAGE_D_SHARED_PAIR_V6'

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

class _EarlyNoGo(Exception):
    """Private control flow: a verified witness, NEVER a complete catalog."""
    def __init__(self, report):
        self.report=report


class _OnlineQuotient:
    """Keep independent original supports modulo Row(B_M)."""
    def __init__(self, model, side, capacity):
        self.own=S.row_basis(model['B'+side])
        self.opp=model['colsB']['Z' if side=='X' else 'X']
        self.capacity=capacity
        self.piv={};self.supports=[];self.checked=0
        self.upper=None;self.kerdim=None

    def add(self,p,max_weight):
        if not p or p.bit_count()>max_weight or S.matvec(self.opp,p):
            raise AssertionError('Streaming witness not in verified base kernel')
        self.checked+=1
        v=S.reduce(S.reduce(p,self.own),self.piv)
        if not v:return False
        self.piv[v.bit_length()-1]=v
        self.supports.append(p)
        return True


def run(g,P,config,model,*,target=14,max_pairs=3500000,max_words=250000,
        max_partner_triplets=5000000,w6_max_pairs=None,w6_max_words=None,
        fresh=None,share_pair_indexes=True):
    # fresh is invocation-local scratch; never trust disk catalogs or a prior seed.
    if fresh is None: fresh={}
    fresh.clear()
    if P<4 or P%2 or config.get('J')!=3 or config.get('L')!=12 or config.get('P')!=P:
        return {'status':'UNDECIDED','reason':'D_THEOREMS_REQUIRE_J3_L12_EVEN_P'}
    if P%4 and any(tag[0] not in 'bd' for group in config['directions'] for tag in group):
        raise ValueError('Odd half modulus requires fixed unit slopes')
    if target not in (10,12,14,16,18,20): raise ValueError('Unsupported target')
    if model['css_space'] is None:
        return {'status':'NO_GO_CERTIFIED','theorem':'D0_CSS_EMPTY',
                'reason':'No CSS-preserving direction in the specified family','scope':'Specified family only'}
    import apm_construct as A
    if not A.try_seed_valid(g,P)['ABC']:
        return {'status':'INVALID_INITIAL_ABC','reason':'Initial seed not ABC-valid'}
    start=time.monotonic(); h=P//2; t=P//4 if P%4==0 else None; wmax=6 if target>12 else 4
    doc={'version':VERSION,'status':'UNDECIDED','P':P,'half_modulus':h,'quarter_modulus':t,
         'target_distance':target,'max_base_weight':wmax,
         'scope':f'J=3,L=12,P={P}; supplied half-period modification family; target d>={target}',
         'input_seed_sha256':sha(g),'family_sha256':sha(config.get('directions')),
         'proof_inputs_recomputed':True,'no_old_catalogs_used':True,
         'root_search_performed':False,'direction_enumeration_performed':False,
         'test_order':['D2_TWO_STAGE_WEIGHT2','D1_ONE_STAGE_LE2','D1_ONE_STAGE_LE4','D1_ONE_STAGE_LE6','D3_UNABSORBABLE'],
         'streaming_D1_D3':True,'test_order_note':('D2 and D1 W2 first; ' if t is not None else 'D1 W2 first (D2 not applicable); ')+'streaming D1 W4; D3 may precede a later D1 W6 rejection',
         'theorem_checks':{},'limitations':['UNDECIDED never means improvement possible',
          'NO_GO is limited to the supplied modification family and specified parameter scope']}
    def finish(**kwargs):
        doc.update(**kwargs,elapsed_seconds=round(time.monotonic()-start,3));return doc
    def reject(theorem,side,bound,reason,**kwargs):
        assert bound<target
        return finish(status='NO_GO_CERTIFIED',theorem=theorem,side=side,
                      certified_upper_bound_d=bound,reason=reason,**kwargs)
    def limited(exc):
        return finish(status='UNDECIDED_RESOURCE_LIMIT',reason='COMPLETE_BASE_LOW_WEIGHT_NOT_AVAILABLE',detail=str(exc))
    try:
        qh,wh=low2_data(g,h)
        if t is not None:qt,wt=low2_data(g,t)
    except ValueError as e:
        return finish(reason='LOW_MODULUS_CSS_NOT_VERIFIED',detail=str(e))
    for side in ('X','Z'):
        if A.rows_from_cols(A.columns(g,h,side),3*h)!=model['B'+side]:
            raise ValueError('Stage D base matrix mismatch')
    doc['ranks']={f'mod{h}':qh}
    fresh['low2']={h:qh}
    if t is not None:
        doc['ranks'][f'mod{t}']=qt
        fresh['low2'][t]=qt
        for side in ('X','Z'):
            rank=qt[side]['logical_rank_le2']; cap=qt[side]['absorption_capacity']+qh[side]['absorption_capacity']
            doc['theorem_checks']['D2_'+side]={f'lambda{t}_le2_rank':rank,'two_stage_capacity':cap,'triggered':rank>cap}
            if rank>cap:
                return reject('D2_TWO_STAGE_WEIGHT2',side,8,'TWO_STAGE_ABSORPTION_CAPACITY_EXCEEDED',
                       **{f'witness_supports_mod{t}':independent_witnesses(wt[side],A.rows_from_cols(A.columns(g,t,side),3*t),cap+1)})
    else:
        doc['theorem_checks']['D2']={'status':'NOT_APPLICABLE','reason':'P/2 is odd; no quarter-modulus two-cover'}
        doc['test_order'].remove('D2_TWO_STAGE_WEIGHT2')
    for side in ('X','Z'):
        rank=qh[side]['logical_rank_le2'];cap=qh[side]['absorption_capacity']
        if rank>cap:
            return reject('D1_ONE_STAGE_LE2',side,4,'ONE_STAGE_ABSORPTION_CAPACITY_EXCEEDED',
                   **{f'witness_supports_mod{h}':independent_witnesses(wh[side],model['B'+side],cap+1)})
    online={side:_OnlineQuotient(model,side,qh[side]['absorption_capacity']) for side in ('X','Z')}
    def observe(side,p,w,*,d3=False):
        tracker=online[side]
        independent=tracker.add(p,w)
        if not independent:return
        rank=len(tracker.piv);cap=tracker.capacity
        if rank>cap:
            key=('D1_' if w==wmax else 'D1_W4_')+side
            doc['theorem_checks'][key]={f'lambda{h}_le{w}_rank_lower_bound':rank,
                'one_stage_capacity':cap,'triggered':True,'catalog_complete':False,
                'checked_supports_prefix':tracker.checked}
            raise _EarlyNoGo(reject(f'D1_ONE_STAGE_LE{w}',side,2*w,
                'ONE_STAGE_ABSORPTION_CAPACITY_EXCEEDED',
                streaming_early_exit=True,partial_catalog_not_reused=True,
                **{f'witness_supports_mod{h}':[list(S.bit_positions(v)) for v in tracker.supports]}))
        if d3 and S.reduce(p,tracker.upper):
            doc['theorem_checks']['D3_'+side]={'upper_absorption_span_rank':len(tracker.upper),
                'dependency_dimension':tracker.kerdim,'triggered':True,'catalog_complete':False,
                'checked_supports_prefix':tracker.checked}
            raise _EarlyNoGo(reject('D3_UNABSORBABLE_LOW_WEIGHT_CLASS',side,2*p.bit_count(),
                'LOW_WEIGHT_CLASS_OUTSIDE_ALL_DIRECTION_ABSORPTION_SUPERSPACE',
                streaming_early_exit=True,partial_catalog_not_reused=True,
                **{f'witness_support_mod{h}':list(S.bit_positions(p))}))
    # Retain two side indexes only within a conservative pair-count budget.
    # At larger P use the old one-index-at-a-time path to limit peak RAM.
    indexes={} if share_pair_indexes and wmax==6 and model['n']*(model['n']-1)<=2000000 else None
    doc['pair_index_sharing_enabled']=indexes is not None
    try:
        records24,words24=L.run(g,P,model,max_pairs=max_pairs,max_words=max_words,
                               on_word=lambda side,p:observe(side,p,4),_indexes=indexes)
    except _EarlyNoGo as exc:return exc.report
    except (L.ResourceLimit,MemoryError) as exc:return limited(exc)
    fresh['w24']=(records24,words24)
    def check_capacity(words,w):
        for side in ('X','Z'):
            own=model['B'+side];opp='Z' if side=='X' else 'X'
            if any(p.bit_count()>w or S.matvec(model['colsB'][opp],p) for p in words[side]):
                raise AssertionError('Unverified base kernel candidate')
            rank=L.quotient_rank(words[side],own);cap=qh[side]['absorption_capacity']
            check={f'lambda{h}_le{w}_rank':rank,'one_stage_capacity':cap,
                   'W2W4_count':len(words24[side]),'W6_count':len(words[side])-len(words24[side]),'triggered':rank>cap}
            doc['theorem_checks'][('D1_' if w==wmax else 'D1_W4_')+side]=check
            if rank>cap:
                return reject(f'D1_ONE_STAGE_LE{w}',side,2*w,'ONE_STAGE_ABSORPTION_CAPACITY_EXCEEDED',
                       **{f'witness_supports_mod{h}':independent_witnesses(words[side],own,cap+1)})
        return None
    r=check_capacity(words24,4)
    if r:return r
    # D3 only needs the independent quotient generators. If all such
    # generators belong to Upper (which contains Row B), every dependent
    # original support belongs as well. Check W24 before starting W6.
    for side,tracker in online.items():
        tracker.upper,tracker.kerdim=absorption_upper(model,side)
        witness=next((p for p in tracker.supports if S.reduce(p,tracker.upper)),None)
        if witness is not None:
            doc['theorem_checks']['D3_'+side]={'upper_absorption_span_rank':len(tracker.upper),
                'dependency_dimension':tracker.kerdim,'triggered':True,'catalog_complete':wmax==4,
                'checked_independent_generators':len(tracker.supports)}
            return reject('D3_UNABSORBABLE_LOW_WEIGHT_CLASS',side,2*witness.bit_count(),
                          'LOW_WEIGHT_CLASS_OUTSIDE_ALL_DIRECTION_ABSORPTION_SUPERSPACE',
                          streaming_early_exit=wmax==6,partial_catalog_not_reused=True,
                          **{f'witness_support_mod{h}':list(S.bit_positions(witness))})
    allwords=words24
    if wmax==6:
        try:
            records6,words6=W6.run(g,P,model,max_pairs=max_pairs if w6_max_pairs is None else w6_max_pairs,
                                 max_words=max_words if w6_max_words is None else w6_max_words,
                                 max_partner_triplets=max_partner_triplets,
                                 on_word=lambda side,p:observe(side,p,6,d3=True),_indexes=indexes)
        except _EarlyNoGo as exc:return exc.report
        except (L.ResourceLimit,MemoryError) as exc:return limited(exc)
        doc['pair_indexes_reused']=sum(bool(r.get('pair_index_reused')) for r in records6.values())
        fresh['w6']=(records6,words6)
        allwords={side:sorted(set(words24[side]+words6[side])) for side in ('X','Z')}
        r=check_capacity(allwords,6)
        if r:return r
    for side in ('X','Z'):
        tracker=online[side]
        upper,kerdim=tracker.upper,tracker.kerdim
        witness=next((p for p in tracker.supports if S.reduce(p,upper)!=0),None)
        if len(tracker.piv)!=doc['theorem_checks']['D1_'+side][f'lambda{h}_le{wmax}_rank']:
            raise AssertionError('Streaming quotient rank disagrees with complete catalog')
        doc['theorem_checks']['D3_'+side]={'upper_absorption_span_rank':len(upper),
            'dependency_dimension':kerdim,f'checked_weight_le{wmax}_supports':len(allwords[side]),'triggered':witness is not None}
        if witness is not None:
            assert S.reduce(witness,S.row_basis(model['B'+side])) !=0
            return reject('D3_UNABSORBABLE_LOW_WEIGHT_CLASS',side,2*witness.bit_count(),
                          'LOW_WEIGHT_CLASS_OUTSIDE_ALL_DIRECTION_ABSORPTION_SUPERSPACE',
                          **{f'witness_support_mod{h}':list(S.bit_positions(witness))})
    return finish(reason='NOT_EXCLUDED_BY_D1_D2_D3')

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
    if not A.try_seed_valid(g,P)['ABC']:
        result={'status':'INVALID_INITIAL_ABC','reason':'Input initial seed fails ABC conditions'}
    else:
        model=S.parse_model(config)
        result=run(g,P,config,model,target=int(data.get('target_distance',14)),max_pairs=args.max_pairs,max_words=args.max_words,
                   max_partner_triplets=args.max_partner_triplets)
    result['input_sha256']=sha({'seed':g,'P':P,'directions':dirs,'target_distance':data.get('target_distance',14)})
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('STATUS='+result['status'])
    print('THEOREM='+str(result.get('theorem','NONE')))
    print('REPORT='+str(args.out))
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
