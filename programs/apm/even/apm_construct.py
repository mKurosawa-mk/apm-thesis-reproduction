#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Single-seed APM proof-directed constructor (V5 W10/W12 incremental).

Inputs: ONE seed, ONE P. Early algebraic no-go is sound; positive distance
certification requires completed base kernel catalog plus full affine quotient
avoidance. Physical minimum-distance search is NEVER performed here.

Currently A/B and the standard active layout have defined semantics only for
J=3, L=12. Even P is supported; odd half-modulus requires translation-only toggles. Python 3.12 stdlib.
"""
from __future__ import annotations
import argparse, collections, gzip, hashlib, json, math, pathlib, sys, os, tempfile
import apm_d14_condition_solver as S
import apm_kernel_catalog as K
import apm_obstacle_orbits as OO
import apm_algebraic_w2w4 as L
import apm_algebraic_w6 as W6
import apm_algebraic_w8 as W8
import apm_physical_w8 as PH
import apm_base_w12 as BW12
import apm_physical_w12 as PH12

VERSION='APM_UNIFIED_SINGLE_SEED_CONSTRUCTOR_V5_20261103'
TAGS=[f'{k}{i}' for k in 'abcd' for i in range(6)]
PHASE67=[['b0'],['b1'],['b2','b4'],['b3','b5'],['a0','a1','c4'],['d0'],
         ['b3','d1'],['d2'],['b2','d3'],['d4'],['b2','b3','d5']]

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

def save(path,obj):
    S.atomic_checkpoint(path,obj)

def seed_from_json(data):
    if (int(data['J']),int(data['L']))!=(3,12):
        raise ValueError('This integration currently supports only J=3,L=12 (A/B semantics)')
    P=int(data['P'])
    if P<4 or P%2:raise ValueError('P must be even and >=4')
    if 'seeds' in data or 'P_values' in data:
        raise ValueError('One invocation accepts exactly one seed and one P; use an external loop')
    g=data['seed']
    if not isinstance(g,dict) or any(k not in g for k in 'abcd'):
        raise ValueError('seed must contain four coefficient vectors a,b,c,d')
    result={k:[int(x) for x in g[k]] for k in 'abcd'}
    if any(len(v)!=6 or any(x<0 or x>=P for x in v) for v in result.values()):
        raise ValueError('Each coefficient vector needs six integers in 0..P-1')
    if any(math.gcd(x,P)!=1 for k in 'ac' for x in result[k]):
        raise ValueError('Multipliers a,c must be units modulo P')
    if int(data.get('target_distance',14)) not in (10,12,14,16,18,20):
        raise ValueError('Target distance supported by generalized proof pipeline: 10,12,14,16,18,20; W>=14 experimental')
    return P,result

def choices_from_json(data):
    fam=data.get('modification_family','translation_half' if int(data['P'])%4 else 'phase67_11bit')
    if fam=='phase67_11bit':ch=[list(x) for x in PHASE67]
    elif fam=='full_half':ch=[[x] for x in TAGS]
    elif fam=='translation_half':ch=[[x] for x in TAGS if x[0] in 'bd']
    elif fam=='custom_half':ch=data.get('directions')
    else:raise ValueError('modification_family must be phase67_11bit, full_half, translation_half or custom_half')
    if not isinstance(ch,list) or not ch or len(ch)>24:
        raise ValueError('directions must contain 1..24 groups')
    allowed=set(TAGS)
    for group in ch:
        if not isinstance(group,list) or not group or len(group)!=len(set(group)) or any(x not in allowed for x in group):
            raise ValueError('Each coefficient direction must be a list of distinct valid tags')
    if int(data['P'])%4 and any(tag[0] in 'ac' for group in ch for tag in group):
        raise ValueError('P=2 mod 4 requires translation-only half-period directions (b,d)')
    # Inter-group overlaps are harmless: XOR toggles cancel, but may create a non-faithful family.
    return ch,fam

def changed(g,P,directions,mask):
    ret={k:list(v) for k,v in g.items()}
    for i in S.bit_positions(mask):
        for tag in directions[i]:
            k,idx=tag[0],int(tag[1:]);ret[k][idx]=(ret[k][idx]+P//2)%P
    return ret

def eij(g,P,i,j):
    return ((g['a'][i]-1)*g['d'][j]-(g['c'][j]-1)*g['b'][i])%P

def abc_ab(g,P):
    active=[];latent=[]
    for i in range(6):
        for j in range(6):
            (active if (i+j)%6!=3 else latent).append((i,j,eij(g,P,i,j)))
    return {'A':all(e==0 for _,_,e in active),'B':any(e!=0 for _,_,e in latent),
            'A_failures':[[i,j,e] for i,j,e in active if e],
            'B_nonzero':[[i,j,e] for i,j,e in latent if e]}

def required_A_equations(g,P,directions):
    """Exact A30 preservation as GF2 affine equations on +P/2 toggles."""
    h=P//2; eqs=[]
    for i in range(6):
        for j in range(6):
            if (i+j)%6==3:continue
            base=eij(g,P,i,j)
            if base%h:raise ValueError('A30 cannot be restored by half-period toggles')
            v=0
            for k in range(len(directions)):
                d=eij(changed(g,P,directions,1<<k),P,i,j)
                step=(d-base)%P
                if step not in (0,h):raise ValueError('A30 non-affine direction (unexpected)')
                if step==h:v|=1<<k
            eqs.append([v,(base//h)&1])
    return eqs

def columns(g,mod,side):
    """Columns for actual H_X/H_Z in the same convention as source solver."""
    q=6; n=12*mod; out=[]
    for block in range(12):
        for x in range(mod):
            c=0; t=block%q
            for row in range(3):
                if side=='X':
                    idx=(t-row)%q
                    k1,k2=('a','b') if block<q else ('c','d')
                    a,b=g[k1][idx]%mod,g[k2][idx]%mod
                    y=(a*x+b)%mod
                else:
                    idx=(row-t)%q
                    k1,k2=('c','d') if block<q else ('a','b')
                    a,b=g[k1][idx]%mod,g[k2][idx]%mod
                    inv=pow(a,-1,mod)
                    y=(inv*(x-b))%mod
                c|=1<<(row*mod+y)
            out.append(c)
    assert len(out)==n
    return out

def rows_from_cols(col,n_rows):
    res=[0]*n_rows
    for j,c in enumerate(col):
        for i in S.bit_positions(c):res[i]|=1<<j
    return res

def same_css(colsx,colsz,mod):
    """Full CSS binary matrix product, no distance search."""
    prod=[0]*(3*mod)
    for a,b in zip(colsx,colsz):
        for r in S.bit_positions(a):prod[r]^=b
    return not any(prod)

def has_four_cycles(columns):
    """Two columns sharing two check rows imply a C4."""
    seen=set()
    for col in columns:
        hits=list(S.bit_positions(col))
        for a in range(len(hits)):
            for b in range(a+1,len(hits)):
                p=(hits[a],hits[b])
                if p in seen:return True
                seen.add(p)
    return False

def metric_low2(g,mod):
    """Exact rank of the quotient span of all weight-2 words; no old catalogs."""
    cols={side:columns(g,mod,side) for side in ('X','Z')}
    row={side:rows_from_cols(cols[side],3*mod) for side in ('X','Z')}
    if not same_css(cols['X'],cols['Z'],mod):
        raise ValueError('Low-modulus CSS is false; no-go theorem inapplicable')
    summary={}
    for side,opp in [('X','Z'),('Z','X')]:
        ownbasis=S.row_basis(row[side]); bucket=collections.defaultdict(list)
        for j,c in enumerate(cols[opp]):bucket[c].append(j)
        # One generating star per duplicate-column group spans all W2 kernels.
        witnesses=[]
        for group in bucket.values():
            for j in group[1:]:witnesses.append((1<<group[0])^(1<<j))
        qbasis=S.row_basis(S.reduce(v,ownbasis) for v in witnesses)
        summary[side]={'rank':len(ownbasis),'capacity':3*mod-len(ownbasis),
                       'low2_logical_rank':len(qbasis),'low2_kernel_generator_count':len(witnesses)}
    return summary

def prescreen(g,P,config,model,*,fresh_low2=None):
    """Only sound sufficient no-go tests. Surviving does NOT mean improvable."""
    result={'status':'NOT_EXCLUDED_BY_CURRENT_FAST_TESTS','theorems':[],
            'P':P,'base_css_affine_dimension':None if model['css_space'] is None else model['css_space'].size_log2()}
    if model['css_space'] is None:
        result.update(status='NO_GO_CERTIFIED',reason='NO_CSS_DIRECTION_IN_SPECIFIED_FAMILY',
                      upper_bound_d=None)
        return result
    q=P//2
    # Exact W2 quotient rank capacity on mod P/2.
    def metric(mod):
        if fresh_low2 is None or mod not in fresh_low2:return metric_low2(g,mod)
        return {side:{'rank':v['rank'],'capacity':v['absorption_capacity'],
                      'low2_logical_rank':v['logical_rank_le2'],
                      'low2_kernel_generator_count':v['weight2_generators']}
                for side,v in fresh_low2[mod].items()}
    lo=metric(q);result['mod_P_over_2']=lo
    for side in ('X','Z'):
        r=lo[side]['low2_logical_rank'];cap=lo[side]['capacity']
        if r>cap:
            result.update(status='NO_GO_CERTIFIED',reason='ONE_STAGE_WEIGHT2_CAPACITY',
                          side=side,upper_bound_d=4,inequality=[r,cap])
            return result
    if P%4==0:
        q4=P//4; lower=metric(q4);result['mod_P_over_4']=lower
        for side in ('X','Z'):
            r=lower[side]['low2_logical_rank']
            cap=lower[side]['capacity']+lo[side]['capacity']
            if r>cap:
                result.update(status='NO_GO_CERTIFIED',reason='TWO_STAGE_WEIGHT2_CAPACITY',
                              side=side,upper_bound_d=8,inequality=[r,cap])
                return result
    result['theorems'].append('Passed only weight-2 quotient tests; no W4/W6 exclusion claimed')
    return result

def try_seed_valid(g,P,model=None):
    ab=abc_ab(g,P)
    if not (ab['A'] and ab['B']):
        return {'A':ab['A'],'B':ab['B'],'C':False,'C4':None,'ABC':False}
    c4={side:has_four_cycles(columns(g,P,side)) for side in ('X','Z')}
    return {'A':ab['A'],'B':ab['B'],'C':not any(c4.values()),
            'C4':c4,'ABC':ab['A'] and ab['B'] and not any(c4.values())}

def make_spec(data):
    P,g=seed_from_json(data)
    directions,fam=choices_from_json(data)
    config={'P':P,'J':3,'L':12,'seed':g,'directions':directions,
            'required_equations':required_A_equations(g,P,directions)}
    return P,g,directions,fam,config

def points_in_space(space,limit):
    """Generate distinct valid affine assignments, without scanning 2^s ambient masks."""
    s=space.s;pivots={p for p,_,_ in space.eqs};free=[i for i in range(s) if i not in pivots]
    for mask in range(min(1<<len(free),limit)):
        sp=space.add_many([(1<<i,(mask>>j)&1) for j,i in enumerate(free)])
        if sp is not None:yield sp.point()

def select_abc_candidate(spaces,config,limit):
    P=config['P'];g=config['seed'];dirs=config['directions'];checks=0
    for sp in spaces:
        for z in points_in_space(sp,max(1,limit-checks)):
            checks+=1
            h=changed(g,P,dirs,z)
            valid=try_seed_valid(h,P)
            if valid['ABC']:
                return z,h,valid,checks
            if checks>=limit:break
        if checks>=limit:break
    return None,None,None,checks

def exact_lowweight_stage(g,P,model,out,args,*,fresh=None):
    """W2/W4 algebraic coefficient congruence enumeration; no physical distance search."""
    try:
        report,words=L.run_report(g,P,model,max_pairs=args.low_max_pairs,
            max_words=args.low_max_words,max_kernel_dim=args.low_max_kernel_dim,
            max_affine_pieces=args.low_max_affine_pieces, _fresh=None if fresh is None else fresh.get('w24'))
    except L.ResourceLimit as exc:
        # Stale support archives must never be mistaken for a completed run.
        (out/'algebraic_w2w4_supports.json.gz').unlink(missing_ok=True)
        report={'status':'UNDECIDED_RESOURCE_LIMIT',
                'reason':str(exc),'basis_catalog_complete_through_weight':0}
        save(out/'algebraic_w2w4_report.json',report)
        return report
    # Include the exact freshly-derived supports to make the scope and
    # arithmetic witnesses inspectable; never import another seed's catalog.
    archive=out/'algebraic_w2w4_supports.json.gz'
    archive.parent.mkdir(parents=True,exist_ok=True)
    content={'version':L.VERSION,'P':P,'base_modulus':P//2,
             'seed_sha256':digest(g),
             'supports':{side:{'W2':[[*S.bit_positions(v)] for v in words[side] if v.bit_count()==2],
                               'W4':[[*S.bit_positions(v)] for v in words[side] if v.bit_count()==4]}
                         for side in ('X','Z')}}
    with tempfile.NamedTemporaryFile('wb',delete=False,dir=archive.parent,prefix='.apm-low-') as fp:
        temp=pathlib.Path(fp.name)
        with gzip.GzipFile(fileobj=fp,mode='wb',compresslevel=6) as gz:
            gz.write(json.dumps(content,separators=(',',':')).encode('utf8'))
    os.replace(temp,archive)
    if fresh is not None and 'w24' not in fresh:
        fresh['w24']=(report['records'],words)
    report=dict(report)
    report['generator']=L.VERSION
    report['P']=P
    report['base_modulus']=P//2
    report['support_archive']=archive.name
    report['support_archive_sha256']=K.file_sha(archive)
    report['seed_sha256']=digest(g)
    report['provenance']='Fresh parity-congruence W2/W4 enumeration from input seed'
    save(out/'algebraic_w2w4_report.json',report)
    return report


def exact_w6_stage(g,P,model,out,args,*,fresh=None):
    """W6 exactly by 3-color incidence, never the final-P distance audit.

    After the complete W2/W4 catalog has been computed and checked,
    enumerate every weight-six base-kernel support from coefficient congruences.
    A no-go conclusion needs a mathematically sufficient capacity or doubled
    absorption obstruction. All other outcomes stay UNDECIDED.
    """
    try:
        records,words6=(fresh['w6'] if fresh is not None and 'w6' in fresh else W6.run(g,P,model,max_pairs=args.w6_max_pairs,
                              max_words=args.w6_max_words,
                              max_partner_triplets=args.w6_max_partner_triplets))
    except (W6.ResourceLimit,L.ResourceLimit) as exc:
        (out/'algebraic_w6_supports.json.gz').unlink(missing_ok=True)
        report={'status':'UNDECIDED_RESOURCE_LIMIT','reason':str(exc),
                'base_catalog_complete_through_weight':4,
                'note':'No W6 absence, no-go or d>=14 asserted'}
        save(out/'algebraic_w6_report.json',report)
        return report

    # Regenerate the W2/W4 certificate from THIS invocation's source input,
    # not from any previously computed seed or other run directory.
    prior=(fresh['w24'][1] if fresh is not None and 'w24' in fresh else
           L.run(g,P,model,max_pairs=args.low_max_pairs,max_words=args.low_max_words)[1])
    allwords={side:prior[side]+words6[side] for side in ('X','Z')}
    for side in ('X','Z'):
        records[side]['quotient_rank_le6']=L.quotient_rank(allwords[side],model['B'+side])
        records[side]['W2W4_count']=len(prior[side])
    no_go=[side for side in ('X','Z') if records[side]['quotient_rank_le6']>
           records[side]['absorption_capacity']]

    archive=out/'algebraic_w6_supports.json.gz'
    content={'version':W6.VERSION,'P':P,'base_modulus':P//2,
             'seed_sha256':digest(g),
             'supports':{side:[[ *S.bit_positions(v)] for v in words6[side]]
                         for side in ('X','Z')}}
    with tempfile.NamedTemporaryFile('wb',delete=False,dir=archive.parent,
                                     prefix='.apm-w6-') as fp:
        temp=pathlib.Path(fp.name)
        with gzip.GzipFile(fileobj=fp,mode='wb',compresslevel=6) as gz:
            gz.write(json.dumps(content,separators=(',',':')).encode('utf8'))
    os.replace(temp,archive)
    info={'generator':W6.VERSION,'status':'NOT_EXCLUDED_BY_W2W4W6',
          'records':records,'basis_catalog_complete_through_weight':6,
          'support_archive':archive.name,
          'support_archive_sha256':K.file_sha(archive),
          'seed_sha256':digest(g),
          'provenance':'Fresh complete mod-P/2 W6 from exact three-color affine congruences',
          'limitations':['W8/W10/W12 and nondoubled physical logicals remain unexamined',
                         'Never infer d>=14 from this necessary condition']}
    if no_go:
        info.update(status='NO_GO_CERTIFIED',reason='ONE_STAGE_WEIGHT6_CAPACITY',
                    side=no_go[0],upper_bound_d=12,
                    independent_quotient_witnesses=L.independent_quotient_witnesses(
                        allwords[no_go[0]],model['B'+no_go[0]],
                        records[no_go[0]]['absorption_capacity']+1))
    elif sum(len(x) for x in words6.values())>args.w6_max_affine_witnesses:
        info.update(status='UNDECIDED_RESOURCE_LIMIT',
                    reason='W6_AFFINE_WITNESS_LIMIT',
                    note='W6 catalog complete but doubled-affine screening skipped by bound')
    else:
        try:
            safe,stats=L.doubled_necessary_conditions(model,allwords,
                 max_kernel_dim=args.low_max_kernel_dim,
                 max_affine_pieces=args.low_max_affine_pieces,
                 max_weight=6)
        except RuntimeError as exc:
            info.update(status='UNDECIDED_RESOURCE_LIMIT',
                        reason='W6_AFFINE_RESOURCE_LIMIT: '+str(exc))
        else:
            info.update(doubled_necessary_conditions=stats,
                        affine_safe_pieces=len(safe),
                        affine_safe_free_dimensions=[sp.size_log2() for sp in safe])
            if not safe:
                info.update(status='NO_GO_CERTIFIED',
                            reason='DOUBLED_W2W4W6_AFFINE_CONSTRAINTS_EMPTY',
                            upper_bound_d=12)
    save(out/'algebraic_w6_report.json',info)
    return info



def exact_w8_stage(g,P,config,model,out,args):
    """Sound W8 BASE catalog only: physical doubled W8 has weight 16."""
    try:
        info=W8.run_report(g,P,config,model,out,workers=args.workers,
            start_root=args.w8_start_root,root_count=args.w8_root_count,
            seconds_limit=args.w8_seconds_limit,node_limit=args.w8_node_limit,
            progress_every=args.progress_every,
            max_pairs=args.w6_max_pairs,max_words=args.w8_max_words,
            max_partner_triplets=args.w6_max_partner_triplets,
            max_joins=args.w8_max_joins)
    except (W8.ResourceLimit,W6.ResourceLimit,L.ResourceLimit) as exc:
        (out/'algebraic_w8_supports.json.gz').unlink(missing_ok=True)
        info={'generator':W8.VERSION,'status':'UNDECIDED_RESOURCE_LIMIT',
              'reason':str(exc),'basis_catalog_complete_through_weight':6,
              'note':'W8 completeness and d>=14 not asserted; no W8 no-go inferred'}
    save(out/'algebraic_w8_report.json',info)
    return info

def _round_cache_key(identity,out,args):
    # Same process only. Include all execution parameters, including caps.
    return digest({'input':identity,'out':str(out.resolve()),
                   'args':{k:str(v) if isinstance(v,pathlib.Path) else v for k,v in vars(args).items()}})


def _screen_artifact_hashes(out, names):
    try:
        return {name:K.file_sha(out/name) for name in names}
    except OSError:
        return None


def save_partial_certificate(data,out,cert,input_sha):
    from verify_partial_doubled import REASON, verify
    independent=verify(data,cert)
    save(out/'partial_doubled_certificate.json',cert)
    save(out/'partial_doubled_verification.json',independent)
    res={'status':'NO_GO_CERTIFIED','stage':'A_B','reason':REASON,
         'input_sha256':input_sha,'scope':'specified_half_period_family',
         'proof_report':'partial_doubled_certificate.json',
         'proof_verification':'partial_doubled_verification.json',
         'catalog_complete':False,'positive_certificate':False}
    save(out/'result.json',res)
    return res


def run(data,out,args,*,_round_cache=None):
    P,g,dirs,family,config=make_spec(data)
    out=pathlib.Path(out);out.mkdir(parents=True,exist_ok=True)
    target=int(data.get('target_distance',14))
    threshold=target-2  # Every kernel word has even weight: J=3 gives odd column parity.
    base_w=max(12,threshold)  # Always retain W12 for established targets.
    identity={'version':VERSION,'config':config,'target_distance':target}
    h=digest(identity)
    mf=out/'INPUT_SHA256.txt'
    if mf.exists() and mf.read_text(encoding='utf8').strip()!=h:
        raise ValueError('Output directory belongs to a different single seed/P/directions')
    mf.write_text(h+'\n',encoding='utf8')
    # An arbitrary unit-multiplier seed is a legitimate *input* to this
    # constructor.  Initial ABC is not a proof obligation: final ABC is.
    # For an initially invalid seed, stage D is skipped (D1-D3 were audited
    # on ABC-valid initial seeds), and A/B may repair A30/B/C4 within the
    # specified half-period family.  This never enlarges the family.
    valid=try_seed_valid(g,P)
    try:model=S.parse_model(config)
    except ValueError as exc:
        res={'status':'NO_GO_CERTIFIED' if 'Base CSS B_X B_Z^T != 0' in str(exc) else 'INVALID_INPUT',
             'reason':str(exc),'input_sha256':h,'scope':'specified_half_period_family'}
        save(out/'result.json',res);return res
    # Only a live, invocation-local cache may bypass completed screens.
    # Never load a cache from disk, and never reuse a resource-limited result.
    cache_key=_round_cache_key(identity,out,args) if _round_cache is not None else None
    cached=(_round_cache is not None and args.stage=='construct' and not args.deep_screen
            and _round_cache.get('key')==cache_key and
            _round_cache.get('hashes')==_screen_artifact_hashes(out,_round_cache.get('hashes',{})))
    if cached:
        low=_round_cache['low']
        print('ROUND_SCREEN_CACHE_HIT: same live seed, limits and screen artifacts',flush=True)
    else:
        if _round_cache is not None:_round_cache.clear()
        # New formal Stage D (existing three no-go theorems). The legacy fast
        # --stage screen remains unchanged for regression compatibility.
        # --stage seed-nogo runs D alone; --stage construct gates A/B/C through D.
        fresh={}
        if args.stage in ('seed-nogo','construct'):
            import apm_seed_nogo_D as STAGED
            dresult=(STAGED.run(g,P,config,model,target=target,fresh=fresh,
                        max_pairs=getattr(args,'low_max_pairs',3500000),
                        max_words=getattr(args,'low_max_words',250000),
                        w6_max_pairs=getattr(args,'w6_max_pairs',3500000),
                        w6_max_words=getattr(args,'w6_max_words',250000),
                        max_partner_triplets=getattr(args,'w6_max_partner_triplets',5000000))
                     if valid['ABC'] else
                     {'status':'UNDECIDED','reason':'D_SKIPPED_INITIAL_SEED_NOT_ABC',
                      'scope':'No D1-D3 no-go assertion; final ABC guard is mandatory','initial_ABC':valid})
            save(out/'seed_nogo_D_report.json',dresult)
            if dresult['status']=='NO_GO_CERTIFIED':
                res={'status':'NO_GO_CERTIFIED','stage':'D','no_go':dresult,
                     'input_sha256':h,'scope':'specified_half_period_family',
                     'proof_report':'seed_nogo_D_report.json'}
                save(out/'result.json',res);return res
            if args.stage=='seed-nogo':
                res={'status':dresult['status'],'stage':'D','no_go':dresult,
                     'input_sha256':h,'report':'seed_nogo_D_report.json',
                     'note':'D non-exclusion never certifies improvement or distance'}
                save(out/'result.json',res);return res
            # For construct, stage A follows only when D did not prove no-go.
        # Exact A30 affine constraints are already fed into config.required_equations.
        quick=prescreen(g,P,config,model,fresh_low2=fresh.get('low2'))
        save(out/'prescreen.json',quick)
        quick_no_go=(quick['status']=='NO_GO_CERTIFIED' and (
            quick.get('upper_bound_d') is None or quick['upper_bound_d']<target))
        if quick_no_go and args.stage!='lowweight':
            res={'status':'NO_GO_CERTIFIED','stage':'D','no_go':quick,'input_sha256':h,
                 'scope':'specified_half_period_family'}
            save(out/'result.json',res);return res
        if args.deep_screen:
            if target!=14:
                raise ValueError('The optional deep-D screen is certified for target 14 only')
            if P!=192:
                raise ValueError('Existing v6 deep filter is proven only at P=192; omit --deep-screen for other P')
            import apm_fast_seed_filter as F
            d=F.screen_config(config,out,workers=args.workers,roots=args.deep_roots,
                              weights=(6,8),seconds_limit=args.seconds_limit,
                              progress_every=args.progress_every,
                              skip_projected_lifts=not args.deep_projected_lifts,
                              skip_projection=False,skip_symbolic=False)
            if d['status'].startswith('IMPOSSIBLE_'):
                res={'status':'NO_GO_CERTIFIED','stage':'D_DEEP',
                     'reason':d['status'],'proof_report':'fast_seed_filter/FAST_SCREEN_RESULT.json',
                     'input_sha256':h,'scope':'specified_half_period_family'}
                save(out/'result.json',res);return res
        if args.stage=='screen':
            res={'status':'UNDECIDED','stage':'D','no_go':quick,'input_sha256':h,
                 'note':'Passing a no-go sufficient condition is not a distance guarantee.'}
            save(out/'result.json',res);return res
        # Coefficient-congruence conditions through BASE W4 are computed without
        # any rooted search. They provide exact doubled-logical necessary conditions,
        # but a surviving candidate is NOT certified d>=14.
        low=exact_lowweight_stage(g,P,model,out,args,fresh=fresh)
        if low['status']=='NO_GO_CERTIFIED':
            res={'status':'NO_GO_CERTIFIED','stage':'A_LOW_W2W4',
                 'reason':low['reason'],'input_sha256':h,
                 'scope':'specified_half_period_family',
                 'proof_report':'algebraic_w2w4_report.json'}
            save(out/'result.json',res);return res
        if args.stage=='lowweight':
            res={'status':'UNDECIDED','stage':'A_LOW_W2W4',
                 'reason':low['status'],
                 'proof_scope':'Base W2/W4 complete if reported; W6-W12 remain unexamined',
                 'input_sha256':h,'report':'algebraic_w2w4_report.json'}
            save(out/'result.json',res);return res
        if args.stage in ('lowweight6','lowweight8','physical8','lowweight12','physical12','construct') and low.get('basis_catalog_complete_through_weight')==4:
            # W6 doubled obstructions have physical weight 12, so they are
            # sound NO-GO only for target >=14. Omit this d14-specific screen
            # entirely in construct mode for the lower goals; the complete root
            # and affine solver still processes every relevant W6 kernel word.
            if args.stage=='construct' and target<14:
                w6={'status':'SKIPPED_TARGET_LT_14',
                    'reason':'W6 d14-specific physical weight-12 screen not needed for target',
                    'basis_catalog_complete_through_weight':4}
                save(out/'algebraic_w6_report.json',w6)
            else:
                w6=exact_w6_stage(g,P,model,out,args,fresh=fresh)
            if w6['status']=='NO_GO_CERTIFIED' and (target>12 or args.stage!='construct'):
                res={'status':'NO_GO_CERTIFIED','stage':'A_LOW_W6',
                     'reason':w6['reason'],'input_sha256':h,
                     'scope':'specified_half_period_family',
                     'proof_report':'algebraic_w6_report.json'}
                save(out/'result.json',res);return res
            if args.stage=='lowweight6':
                res={'status':'UNDECIDED','stage':'A_LOW_W6',
                     'reason':w6['status'],
                     'proof_scope':'Base W2/W4/W6 complete if reported; W8-W12 and nondoubled physical obstacles remain',
                     'input_sha256':h,'report':'algebraic_w6_report.json'}
                save(out/'result.json',res);return res
        elif args.stage=='lowweight6':
            res={'status':'UNDECIDED','stage':'A_LOW_W6',
                 'reason':'W2W4_COMPLETE_CATALOG_REQUIRED',
                 'input_sha256':h,'report':'algebraic_w2w4_report.json'}
            save(out/'result.json',res);return res
        fresh.clear()
        if (_round_cache is not None and args.stage=='construct' and not args.deep_screen
            and dresult.get('reason')=='NOT_EXCLUDED_BY_D1_D2_D3'
            and low.get('status')=='NOT_EXCLUDED_BY_W2W4'
            and w6.get('status') in ('NOT_EXCLUDED_BY_W2W4W6','SKIPPED_TARGET_LT_14')):
            names=['seed_nogo_D_report.json','prescreen.json','algebraic_w2w4_report.json',
                   'algebraic_w2w4_supports.json.gz','algebraic_w6_report.json']
            if target>=14:names.append('algebraic_w6_supports.json.gz')
            hashes=_screen_artifact_hashes(out,names)
            if hashes is not None:
                _round_cache.update(key=cache_key,hashes=hashes,low=low)
                print('ROUND_SCREEN_CACHE_STORED: completed screens, live session only',flush=True)
    if args.stage in ('lowweight8','physical8','lowweight12','physical12'):
        if low.get('basis_catalog_complete_through_weight')!=4 or \
           w6.get('basis_catalog_complete_through_weight')!=6:
            res={'status':'UNDECIDED','stage':'A_LOW_W8',
                 'reason':'COMPLETE_W2W4W6_CATALOG_REQUIRED',
                 'input_sha256':h,
                 'report':'algebraic_w6_report.json'}
            save(out/'result.json',res);return res
        w8=exact_w8_stage(g,P,config,model,out,args)
        if args.stage=='physical8':
            if w8.get('basis_catalog_complete_through_weight')!=8:
                res={'status':'UNDECIDED','stage':'A_PHYSICAL_W8',
                     'reason':'W8_BASE_CATALOG_NOT_COMPLETE',
                     'root_counts':w8.get('root_counts'),
                     'input_sha256':h,'report':'algebraic_w8_report.json'}
                save(out/'result.json',res);return res
            try:
                ph=PH.run_report(g,P,model,out,max_kernel_dim=args.physical_max_kernel_dim,
                     progress_every=args.progress_every,
                     max_supports_per_side=args.physical_max_supports_per_side)
            except (RuntimeError,MemoryError) as exc:
                ph={'status':'UNDECIDED_RESOURCE_LIMIT',
                    'reason':str(exc),'base_catalog_complete_through_weight':8}
            save(out/'physical_w8_report.json',ph)
            res={'status':ph['status'] if ph['status']=='NO_GO_CERTIFIED' else 'UNDECIDED',
                 'stage':'A_PHYSICAL_W8','reason':ph.get('reason'),
                 'proof_scope':'Physical weight <= 12 from exact base supports <=8; negative-only.',
                 'input_sha256':h,'report':'physical_w8_report.json'}
            save(out/'result.json',res);return res
        if args.stage in ('lowweight12','physical12'):
            if w8.get('basis_catalog_complete_through_weight')!=8:
                res={'status':'UNDECIDED','stage':'A_LOW_W10_W12',
                     'reason':'W8_BASE_CATALOG_NOT_COMPLETE',
                     'root_counts':w8.get('root_counts'),
                     'input_sha256':h,'report':'algebraic_w8_report.json'}
                save(out/'result.json',res);return res
            base_dir=out/'base_kernel'
            start=args.start_root
            if start is None:
                start=0
                if args.root_count:
                    for r in range(model['n']):
                        if any(not K.rooted_path(base_dir,side,r).is_file()
                               for side in ('X','Z')):
                            start=r;break
            # Weight-12 rooted circuits: each root may resume from a hash-locked
            # checkpoint. Partial completed roots are valid NEGATIVE input.
            K.run(config,base_dir,w=base_w,workers=args.workers,
                  start_root=start,root_count=args.root_count,
                  node_limit=args.node_limit,seconds_limit=args.seconds_limit,
                  progress_every=args.progress_every)
            try:
                b12,words=BW12.compile_report(g,P,model,out,
                    max_words=args.base12_max_words,max_joins=args.base12_max_joins,
                    max_progress_circuits=args.base12_progress_circuits)
            except (BW12.ResourceLimit,MemoryError) as exc:
                res={'status':'UNDECIDED','stage':'A_LOW_W10_W12',
                     'reason':'BASE12_RESOURCE_LIMIT: '+str(exc),
                     'input_sha256':h,'report':'base_kernel/APM_KERNEL_CATALOG_REPORT.json'}
                save(out/'result.json',res);return res
            if args.stage=='lowweight12':
                res={'status':'UNDECIDED','stage':'A_LOW_W10_W12',
                     'reason':b12['status'],'root_counts':b12['root_counts'],
                     'basis_catalog_complete_through_weight':b12['basis_catalog_complete_through_weight'],
                     'W10W12_counts':{sd:{k:b12['records'][sd][k] for k in ('W10_count','W12_count')}
                                      for sd in ('X','Z')},
                     'input_sha256':h,'report':'algebraic_w10w12_report.json',
                     'proof_scope':'Base W2-W12 only; physical d>=14 remains UNDECIDED.'}
                save(out/'result.json',res);return res
            try:
                ph12=PH12.run_report(g,P,model,out,
                    max_kernel_dim=args.physical_max_kernel_dim,
                    progress_every=args.progress_every,
                    max_supports_per_side=args.physical_max_supports_per_side)
            except (RuntimeError,MemoryError) as exc:
                res={'status':'UNDECIDED','stage':'A_PHYSICAL_W12',
                     'reason':'PHYSICAL12_RESOURCE_LIMIT: '+str(exc),
                     'input_sha256':h,'report':'algebraic_w10w12_report.json'}
                save(out/'result.json',res);return res
            res={'status':'NO_GO_CERTIFIED' if ph12['status']=='NO_GO_CERTIFIED' else 'UNDECIDED',
                 'stage':'A_PHYSICAL_W12','reason':ph12['reason'],
                 'root_counts':b12['root_counts'],
                 'basis_catalog_complete_through_weight':b12['basis_catalog_complete_through_weight'],
                 'directions_proven_bad':ph12['directions_proven_bad'],
                 'remaining_directions_not_excluded':ph12['remaining_directions_not_excluded'],
                 'proof_scope':'Physical W<=12 exact for VERIFIED base supports. Partial: negative only.',
                 'input_sha256':h,'report':'physical_w12_report.json'}
            save(out/'result.json',res);return res
        res={'status':'UNDECIDED','stage':'A_LOW_W8',
             'reason':w8['status'],
             'basis_catalog_complete_through_weight':w8.get('basis_catalog_complete_through_weight',6),
             'proof_scope':'Only mod-P/2 W2/W4/W6/W8. Doubled W8 has physical weight 16; non-doubled logicals unexamined.',
             'input_sha256':h,'report':'algebraic_w8_report.json'}
        save(out/'result.json',res);return res
    partial_certificate=getattr(args,'partial_doubled_certificate',None)
    if partial_certificate is not None:
        cert=json.loads(partial_certificate.read_text(encoding='utf-8-sig'))
        return save_partial_certificate(data,out,cert,h)
    # If the inexpensive low-weight algebraic screen hits a resource cap,
    # the older complete root strategy remains available as a safe fallback.
    # CONSTRUCTION PHASE (A): complete root generation on the FIXED HALF-SIZE BASE,
    # not a physical full-P distance audit of the completed candidate.
    base_dir=out/'base_kernel'
    start_root=args.start_root
    if start_root is None:
        start_root=0
        if args.root_count:
            for r in range(model['n']):
                if not all(K.rooted_path(base_dir,side,r).is_file() for side in ('X','Z')):
                    start_root=r;break
    if getattr(args,'symmetry_a',False):
        if getattr(args,'a_engine','legacy')=='okada':
            import apm_okada_A_adapter as ORBIT
        else:
            import apm_orbit_catalog as ORBIT
        # With no explicitly selected start root, use the next unfinished
        # canonical root; all other roots are reconstructed only after the
        # exact input-matrix translation symmetry and canonical completeness
        # have been verified.
        proof_options={}
        if getattr(args,'a_engine','legacy')=='okada' and _round_cache is not None:
            if 'proof_cache' not in _round_cache:_round_cache['proof_cache']=ORBIT.LiveProofCache()
            proof_options['proof_cache']=_round_cache['proof_cache']
            if base_w>=14:proof_options['defer_partial_export']=True
        if (getattr(args,'a_engine','legacy')=='okada' and target>=16 and P%4==0 and
                family=='full_half' and not getattr(args,'no_early_doubled',False)):
            from apm_early_doubled import search
            seen=set() if _round_cache is None else _round_cache.setdefault('partial_doubled_scanned',set())
            proof_options['partial_probe']=lambda sym:search(data,model,base_dir,sym,seen)
        status=ORBIT.run(config,base_dir,w=base_w,workers=args.workers,
                    start_root=args.start_root,root_count=args.root_count,
                    node_limit=args.node_limit,seconds_limit=args.seconds_limit,
                    progress_every=args.progress_every,structural_a=getattr(args,'structural_a',False),
                    max_composed_words=getattr(args,'max_composed_words',None),**proof_options)
    else:
        status=K.run(config,base_dir,w=base_w,workers=args.workers,
                     start_root=start_root,root_count=args.root_count,
                     node_limit=args.node_limit,seconds_limit=args.seconds_limit,
                     progress_every=args.progress_every,
                     max_composed_words=getattr(args,'max_composed_words',None))
    if status['status']=='PARTIAL_DOUBLED_CERTIFICATE':
        return save_partial_certificate(data,out,status['certificate'],h)
    if status['status']!='PASS_COMPLETE_P_HALF_KERNEL_CATALOG':
        res={'status':'UNDECIDED','stage':'A','reason':status.get('resource_reason','BASE_KERNEL_CATALOG_INCOMPLETE'),
             'root_counts':status['root_counts'],'roots_expected_per_side':status['expected_roots_per_side'],
             'last_root_window_start':start_root,
             'input_sha256':h,'warning':f'Partial base roots cannot certify d>={target}.'}
        if status.get('partial_export_deferred') is True:
            res.update(partial_export_deferred=True,root_counts_kind=status['root_counts_kind'],
                       orbit_coverage_counts=status['orbit_coverage_counts'],
                       canonical_roots_expected_per_side=status['canonical_roots_expected_per_side'])
        save(out/'result.json',res);return res
    # DERIVE CONDITIONS (A), SOLVE ALGEBRAICALLY (B): symbolic sets, including
    # all doubled, non-row, and row-quotient branches. Full-P distance search is absent.
    if base_w>=14:
        import apm_stream_catalog as SC
        expected_low=None
        if low.get('basis_catalog_complete_through_weight')==4:
            with gzip.open(out/'algebraic_w2w4_supports.json.gz','rt',encoding='utf8') as f:
                observed=json.load(f)['supports']
            expected_low={side:{tuple(v) for t in ('W2','W4') for v in observed[side][t]} for side in ('X','Z')}
        complete_model=S.parse_model(config)
        if complete_model['w13_required']:
            res={'status':'UNDECIDED','stage':'A_B','reason':'ODD_WEIGHT_BOUND_NOT_PROVEN','input_sha256':h}
            save(out/'result.json',res);return res
        try:
            with SC.prepare(out/'base_kernel'/'APM_COMPLETE_KERNEL_CATALOG.json',complete_model,config,threshold,out,expected_low) as (orbit_cat,orbit_report,active_counts):
                print('OBSTACLE_ORBITS='+json.dumps(orbit_report,sort_keys=True),flush=True)
                with (out/'derived_conditions.jsonl').open('w',encoding='utf8') as f:
                    def sink(obj):f.write(json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\n')
                    safe,stats,_=S.analyze(complete_model,orbit_cat,max_kernel_dim=args.max_kernel_dim,
                        progress_every=args.progress_every,condition_sink=sink,threshold=threshold,
                        max_raw_corrections=(None if args.max_r_combinations==0 else args.max_r_combinations))
        except S.ResourceLimit as exc:
            res={'status':'UNDECIDED','stage':'A_B','reason':str(exc),'input_sha256':h,
                 'warning':'Full base kernel is complete but high-weight R condition enumeration is not; NO distance certificate.'}
            save(out/'result.json',res);return res
    else:
        cert_catalog=json.loads((out/'base_kernel'/'APM_COMPLETE_KERNEL_CATALOG.json').read_text(encoding='utf8'))
        # A proven complete rooted catalog must agree with the separate exact
        # congruence enumeration for W2/W4. This is not a final-P distance audit.
        if low.get('basis_catalog_complete_through_weight')==4:
            archived_path=out/'algebraic_w2w4_supports.json.gz'
            with gzip.open(archived_path,'rt',encoding='utf8') as f:
                observed=json.load(f)['supports']
            for side in ('X','Z'):
                actual={tuple(v) for v in cert_catalog[side] if len(v) in (2,4)}
                algebraic={tuple(v) for t in ('W2','W4') for v in observed[side][t]}
                if actual!=algebraic:
                    raise ValueError(f'Complete rooted catalog contradicts independent algebraic W2/W4 catalog ({side})')
        # W12 root enumeration is retained for all goals in this first version.
        # Only the words relevant to weight < target enter the symbolic solver.
        active_catalog={side:[v for v in cert_catalog[side] if len(v)<=threshold]
                        for side in ('X','Z')}
        config.update(catalog=active_catalog,catalog_complete=True,catalog_verified_by_program=True,
                      catalog_provenance={'type':'fresh_complete_rooted_catalog',
                                          'sha256':status['catalog_sha256'],
                                          'input_sha256':h})
        complete_model=S.parse_model(config)
        cat,_,_=S.make_catalog(complete_model,'given',threshold=threshold)
        # The exact support masks now own all active words. Drop the raw JSON
        # lists before the potentially large symbolic stage; C rereads the file.
        complete_model['catalog_data']={}
        config.pop('catalog',None)
        del cert_catalog,active_catalog
        if complete_model['w13_required']:
            res={'status':'UNDECIDED','stage':'A_B','reason':'ODD_WEIGHT_BOUND_NOT_PROVEN',
                 'input_sha256':h}
            save(out/'result.json',res);return res
        # Full catalog stays intact for C and all previous completeness checks.
        if OO.translation(config)['projected_order']>1:
            orbit_cat,orbit_report=OO.representatives(cat,config,threshold)
            if all(len(orbit_cat[side])==len(cat[side]) for side in ('X','Z')):
                orbit_cat,orbit_report=cat,None
        else:
            orbit_cat,orbit_report=cat,None  # no useful projected symmetry
        print('OBSTACLE_ORBITS='+json.dumps(orbit_report,sort_keys=True),flush=True)
        with (out/'derived_conditions.jsonl').open('w',encoding='utf8') as f:
            def sink(obj):f.write(json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\n')
            try:
                safe,stats,_=S.analyze(complete_model,orbit_cat,max_kernel_dim=args.max_kernel_dim,
                                       progress_every=args.progress_every,condition_sink=sink,
                                       threshold=threshold,
                                       max_raw_corrections=(None if args.max_r_combinations==0 else args.max_r_combinations))
            except S.ResourceLimit as exc:
                res={'status':'UNDECIDED','stage':'A_B',
                     'reason':str(exc),'input_sha256':h,
                     'warning':'Full base kernel is complete but high-weight R condition enumeration is not; NO distance certificate.'}
                save(out/'result.json',res)
                return res
        active_counts={side:len(cat[side]) for side in ('X','Z')}
    save(out/'algebraic_conditions_result.json',
         {'status':'COMPLETE_ALGEBRAIC_CONDITIONS',
          'safe_affine_pieces':len(safe),
          'safe_affine_spaces':[{'equations':[[m,b] for _,m,b in sp.eqs],
                                 'free_dim':sp.size_log2()} for sp in safe],
          'conditions_processed':stats,'target_distance':target,
          'analysis_weight_threshold':threshold,
          'local_quotient_method':'particular_plus_independent_kernel_basis',
          'active_catalog_counts':active_counts,
          'obstacle_orbits':orbit_report,
          'base_catalog_sha256':status['catalog_sha256'],
          'input_sha256':h})
    if not safe:
        res={'status':'NO_GO_CERTIFIED','stage':'A_B',
             'reason':'COMPLETE_SYMBOLIC_OBSTACLES_COVER_ALL_DIRECTIONS',
             'input_sha256':h,'scope':'specified_half_period_family',
             'condition_report':'algebraic_conditions_result.json','obstacle_orbits':orbit_report}
        save(out/'result.json',res);return res
    # B noncommutativity and C (girth) are structural guards of the algebraic
    # solution itself. They are NOT minimum-distance checks.
    # An attempt bound of zero means exhaustive finite examination of all
    # algebraically-safe assignments; otherwise incomplete guards are NEVER
    # reported as mathematical NO_GO.  The spaces form the disjoint partition
    # emitted by the exact affine subtraction routine.
    safe_count=sum(1 << sp.size_log2() for sp in safe)
    attempt_limit=safe_count if args.max_candidate_attempts==0 else args.max_candidate_attempts
    z,improved,checks,examined=select_abc_candidate(safe,config,attempt_limit)
    if z is None:
        if examined>=safe_count:
            res={'status':'NO_GO_CERTIFIED','stage':'B',
                 'reason':'ALL_AFFINE_SAFE_DIRECTIONS_FAIL_FINAL_ABC_GUARD',
                 'input_sha256':h,'examined':examined,
                 'scope':'specified_half_period_family',
                 'algebraic_safe_affine_pieces':len(safe)}
        else:
            res={'status':'UNDECIDED','stage':'B',
                 'reason':'ABC_VALID_DIRECTION_NOT_FOUND_WITHIN_ATTEMPT_LIMIT',
                 'input_sha256':h,'examined':examined,'safe_assignment_upper_bound':safe_count,
                 'algebraic_safe_affine_pieces':len(safe)}
        save(out/'result.json',res);return res
    res={'status':'CONSTRUCTED_BY_THEOREM','stage':'B','J':3,'L':12,'P':P,'target_distance':target,
         'analysis_weight_threshold':threshold,
         'local_quotient_method':'particular_plus_independent_kernel_basis',
         'seed':g,'improved_coefficients':improved,'direction_mask':z,
         'direction_bits':list(S.bit_positions(z)),'modification_family':family,
         'initial_ABC':valid,'improved_ABC':checks,
         'proof':f'Complete base kernel through weight {base_w} + exact affine obstructions for physical weight <= {threshold} including stabilizer quotient',
         'algebraic_safe_affine_pieces':len(safe),'conditions_processed':stats,
         'obstacle_orbits':orbit_report,
         'root_report':'base_kernel/APM_KERNEL_CATALOG_REPORT.json',
         'catalog_sha256':status['catalog_sha256'],
         'algebraic_conditions_file':'derived_conditions.jsonl',
         'input_sha256':h,
         'limitations':['High-target W14/W16/W18 path is experimental and its complete large-P end-to-end execution is not yet demonstrated.' if target>=16 else 'Established W12 pipeline.',
                        'Mathematical guarantee is conditional on the correctness/completeness of the included rooted enumeration and affine obstruction engine.',
                        'B noncommutativity is checked; independent Active-Latent Breaking is not claimed.',
                        'No physical full-P minimum distance search was run.']}
    save(out/'result.json',res);return res

def main(argv=None,*,_round_cache=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',required=True,type=pathlib.Path)
    p.add_argument('--out',required=True,type=pathlib.Path)
    p.add_argument('--partial-doubled-certificate',type=pathlib.Path)
    p.add_argument('--no-early-doubled',action='store_true')
    p.add_argument('--stage',choices=['screen','seed-nogo','lowweight','lowweight6','lowweight8','physical8','lowweight12','physical12','construct'],default='screen',
                   help='screen: legacy W2-only fast check; seed-nogo: all existing D theorems; lowweight: W2/W4; lowweight6: through W6; lowweight8: through base W8; physical8: necessary W8-derived physical obstructions; lowweight12: W10/W12 rooted base; physical12: W<=12 negative-only physical; construct: complete symbolic construction')
    p.add_argument('--max-r-combinations',type=int,default=20000000,
                   help='Hard limit for naive R>=4 full enumeration; 0 disables guard and may run extremely long')
    p.add_argument('--max-composed-words',type=int,default=None,
                   help='W>=14 full kernel catalog size cap (default 200000; resource limit is undecided)')
    p.add_argument('--low-max-pairs',type=int,default=3500000,help='Per-side pair limit for exact base W2/W4 algebraic enumeration')
    p.add_argument('--low-max-words',type=int,default=250000,help='W2+W4 support count cap (resource limit -> undecided)')
    p.add_argument('--low-max-kernel-dim',type=int,default=12)
    p.add_argument('--low-max-affine-pieces',type=int,default=200000)
    p.add_argument('--w6-max-pairs',type=int,default=3500000)
    p.add_argument('--w6-max-words',type=int,default=250000)
    p.add_argument('--w6-max-partner-triplets',type=int,default=5000000)
    p.add_argument('--w6-max-affine-witnesses',type=int,default=2000)
    p.add_argument('--w8-root-count',type=int,default=0,
                   help='0=all remaining; positive=bounded W8 root pilot per side')
    p.add_argument('--w8-start-root',type=int,default=None,
                   help='W8 start root; defaults to first missing root when root-count positive')
    p.add_argument('--w8-seconds-limit',type=float,default=3.0,
                   help='Per-W8-root CPU-time limit in each call (0=no time cap)')
    p.add_argument('--w8-node-limit',type=int,default=0,
                   help='Per-W8-root node budget (0=no node cap)')
    p.add_argument('--w8-max-words',type=int,default=250000,
                   help='W8 support cap before reporting resource-limited undecided')
    p.add_argument('--w8-max-joins',type=int,default=4000000,
                   help='Disjoint W2+W6 / W4+W4 composition pair cap')
    p.add_argument('--physical-max-kernel-dim',type=int,default=12,
                   help='Upper bound on stabilizer-relation kernel dimension in exact physical screen')
    p.add_argument('--physical-max-supports-per-side',type=int,default=0,
                   help='0=all available base supports; positive=partial negative-only pilot')
    p.add_argument('--base12-max-words',type=int,default=250000,
                   help='W<=12 composed support budget (resource -> UNDECIDED)')
    p.add_argument('--base12-progress-circuits',type=int,default=2000,
                   help='Max verified W10/W12 circuit witnesses per side from incomplete root checkpoints; 0=ignore')
    p.add_argument('--base12-max-joins',type=int,default=4000000,
                   help='W<=12 composition work budget (resource -> UNDECIDED)')
    p.add_argument('--workers',type=int,default=4)
    p.add_argument('--deep-screen',action='store_true',
                   help='Optional stronger v6 no-go filter, P=192 only')
    p.add_argument('--deep-roots',type=int,default=4,
                   help='Roots per side for optional v6 screen (0=all)')
    p.add_argument('--deep-projected-lifts',action='store_true',
                   help='Optional v6 mod48/32/96 projected/fiber lifts; costly')
    p.add_argument('--start-root',type=int,default=None,
                   help='Optional manual root start; omitted=auto next incomplete when root-count>0')
    p.add_argument('--symmetry-a',action='store_true',
                   help='Verify translation automorphisms of the fresh mod-P/2 matrices and enumerate only canonical W12 root orbits')
    p.add_argument('--a-engine',choices=('legacy','okada'),default='legacy',help='Stage A only: old pair/root DFS or independently proof-replayed Okada circuit DFS')
    p.add_argument('--structural-a',action='store_true',
                   help='Exact check-vertex budget pruning and 1/2-column algebraic closure; requires --symmetry-a')
    p.add_argument('--root-count',type=int,default=0,
                   help='0=all remaining; for first run use a small positive count as a pilot')
    p.add_argument('--seconds-limit',type=float,default=3,
                   help='seconds per root in each execution (0=unlimited)')
    p.add_argument('--node-limit',type=int,default=0)
    p.add_argument('--progress-every',type=int,default=30)
    p.add_argument('--max-kernel-dim',type=int,default=12)
    p.add_argument('--max-candidate-attempts',type=int,default=2048,help='0 means exhaustive on all safe assignments')
    args=p.parse_args(argv)
    if args.structural_a and not args.symmetry_a:p.error('--structural-a requires --symmetry-a')
    if args.workers<1 or args.root_count<0 or args.seconds_limit<0 or args.max_candidate_attempts<0 or args.low_max_pairs<0 or args.low_max_words<0 or args.w6_max_pairs<0 or args.w6_max_words<0 or args.w6_max_partner_triplets<0 or args.w6_max_affine_witnesses<0 or args.w8_root_count<0 or args.w8_seconds_limit<0 or args.w8_node_limit<0 or args.w8_max_words<0 or args.w8_max_joins<0 or args.physical_max_kernel_dim<0 or args.physical_max_supports_per_side<0 or args.base12_max_words<0 or args.base12_max_joins<0 or args.base12_progress_circuits<0 or (args.w8_start_root is not None and args.w8_start_root<0):
        p.error('Invalid execution limits')
    data=json.loads(args.input.read_text(encoding='utf-8-sig'))
    try:
        report=run(data,args.out,args,_round_cache=_round_cache)
    except Exception as exc:
        # An exception is never a no-go or distance certificate.
        print('STOP_WITHOUT_CERTIFICATION='+str(exc),file=sys.stderr)
        raise
    print('STATUS='+report['status'])
    print('REPORT='+str(args.out/'result.json'))
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
