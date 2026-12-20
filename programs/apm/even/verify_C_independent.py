#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only, fail-closed verification of a D->A->B candidate certificate.

Verifies matrix relations by an independent explicit-column constructor,
checks all rooted catalog records via the original catalog verifier and
independently evaluates EVERY emitted affine obstacle at the proposed mask.
This does not by itself independently derive the mathematical completeness of
all obstructions: its proof is conditional on the proved root/affine engines.
"""
from __future__ import annotations
import argparse, collections, hashlib, json, pathlib


def require(cond, message):
    if not cond:
        raise ValueError(message)


def digest_bytes(path):
    h=hashlib.sha256()
    with path.open('rb') as fp:
        for chunk in iter(lambda:fp.read(1<<20),b''):h.update(chunk)
    return h.hexdigest()


def read_json(path):
    require(path.is_file(), f'MISSING: {path}')
    return json.loads(path.read_text(encoding='utf-8-sig'))


def echelon_basis(rows):
    b={}
    for v in rows:
        v=int(v)
        while v:
            k=v.bit_length()-1
            if k not in b:
                b[k]=v
                break
            v^=b[k]
    return b


def basis_rank(rows):
    return len(echelon_basis(rows))


def in_rowspace(basis, vector):
    while vector:
        pivot=vector.bit_length()-1
        if pivot not in basis:return False
        vector ^= basis[pivot]
    return True


def column_builder(g, P, side):
    # Separate from apm_construct.columns and the two-sheet solver.
    cols=[]
    for block in range(12):
        t=block%6
        maps=[]
        for row in range(3):
            if side=='X':
                i=(t-row)%6
                slope=g['a' if block<6 else 'c'][i]
                shift=g['b' if block<6 else 'd'][i]
            else:
                i=(row-t)%6
                slope=pow(g['c' if block<6 else 'a'][i],-1,P)
                shift=(-slope*g['d' if block<6 else 'b'][i])%P
            maps.append((row*P,slope,shift))
        for x in range(P):
            bits=0
            for offset,slope,shift in maps:
                bits |= 1 << (offset+(slope*x+shift)%P)
            cols.append(bits)
    return cols


def verify_orbit_geometry(config, report):
    import math
    P=int(config['P']); h=P//2; g=config['seed']; dirs=config['directions']
    require(report.get('version')=='COMMON_PHYSICAL_TRANSLATION_V11','ORBIT_VERSION')
    require(P%2==0 and P>=4 and (config['J'],config['L'])==(3,12),'ORBIT_SCOPE')
    require(P%4==0 or all(tag[0] in 'bd' for group in dirs for tag in group),'ORBIT_ODD_HALF_SLOPE_TOGGLE')
    ds=report['column_shifts']; rs=report['row_shifts']; step=report['physical_period']
    require(type(step) is int and 1<=step<=P and P%step==0,'ORBIT_PERIOD')
    require(len(ds)==12 and all(type(x) is int and 0<=x<P for x in ds),'ORBIT_COLS')
    require(ds[0]==step%P and all(math.gcd(x,P)==step for x in ds),'ORBIT_ORDER')
    require(set(rs)=={'X','Z'} and all(len(v)==3 and all(type(x) is int and 0<=x<P for x in v) for v in rs.values()),'ORBIT_ROWS')
    order=h//math.gcd(h,step)
    require(report['physical_order']==P//step and report['projected_order']==order,'ORBIT_REPORTED_ORDER')
    variants=[g]
    for group in dirs:
        gg={k:list(g[k]) for k in 'abcd'}
        for tag in group:
            k,i=tag[0],int(tag[1:]);gg[k][i]=(gg[k][i]+h)%P
        variants.append(gg)
    if order>1:
        for gg in variants:
            for side in 'XZ':
                cols=column_builder(gg,P,side)
                # Independently build physical column permutation and rotate
                # each check block. Compare every edge, not just slopes.
                rm=(1<<P)-1
                for j,c in enumerate(cols):
                    b,x=divmod(j,P); moved=0
                    for r,d in enumerate(rs[side]):
                        v=(c>>(r*P))&rm
                        moved|=(((v<<d)|(v>>(P-d)))&rm)<<(r*P)
                    require(moved==cols[b*P+(x+ds[b])%P],'ORBIT_PHYSICAL_EDGE_MISMATCH')
    return h, ds, order


def audit_obstacle_orbits(config, catalog, threshold, report, *, representative_sets=None):
    h, ds, order = verify_orbit_geometry(config, report)
    counts={}; hashes={}
    for side in 'XZ':
        words={tuple(sorted(v)) for v in catalog[side] if len(v)<=threshold}
        pending=set(words); representatives=[]
        while pending:
            p=pending.pop(); orbit={p}; q=p
            for _ in range(1,order+1):
                q=tuple(sorted((j//h)*h+(j%h+ds[j//h])%h for j in q))
                if q==p:break
                require(q in pending,'ORBIT_CATALOG_NOT_CLOSED')
                pending.remove(q);orbit.add(q)
            require(q==p,'ORBIT_NOT_CLOSED')
            representatives.append(min(sum(1<<j for j in v) for v in orbit))
        representatives.sort(key=lambda v:(v.bit_count(),v))
        if representative_sets is not None:representative_sets[side]=set(representatives)
        hashes[side]=hashlib.sha256(''.join(f'{v:x}\n' for v in representatives).encode('ascii')).hexdigest()
        counts[side]={'full':len(words),'representatives':len(representatives),
                      'doubled_full':sum(len(v)<=threshold//2 for v in words),
                      'doubled_representatives':sum(v.bit_count()<=threshold//2 for v in representatives)}
    require(counts==report['counts'] and hashes==report['representative_sha256'],'ORBIT_REPRESENTATIVE_MISMATCH')
    return counts


def matrix_audit(g, P):
    cols={side:column_builder(g,P,side) for side in ('X','Z')}
    n=12*P;m=3*P
    require(len(cols['X'])==n and len(cols['Z'])==n,'Bad column dimensions')
    rows={side:[0]*m for side in ('X','Z')}
    pairset={side:set() for side in ('X','Z')}
    for side in ('X','Z'):
        for j,c in enumerate(cols[side]):
            pos=[]
            while c:
                bit=c&-c;c-=bit
                idx=bit.bit_length()-1
                rows[side][idx] |= 1<<j
                pos.append(idx)
            require(len(pos)==3,f'Bad column weight: {side}:{j}')
            for ia in range(3):
                for ib in range(ia+1,3):
                    pair=(pos[ia],pos[ib])
                    require(pair not in pairset[side],f'4-cycle present {side}: {pair}')
                    pairset[side].add(pair)
    # CSS parity by independent column incidence construction.
    prod=[0]*m
    for a,b in zip(cols['X'],cols['Z']):
        while a:
            bit=a&-a;a-=bit
            prod[bit.bit_length()-1]^=b
    require(not any(prod),'CSS H_X H_Z^T is not zero')
    rx=basis_rank(rows['X']);rz=basis_rank(rows['Z'])
    return {'n':n, 'rank_HX':rx,'rank_HZ':rz,'k':n-rx-rz,
            'CSS':True,'no_four_cycle_X':True,'no_four_cycle_Z':True}


def in_affine(eq,mask):
    return all(((int(m)&mask).bit_count()%2)==int(b) for m,b in eq)


def iter_condition_records(path):
    require(path.is_file(),f'NO_DERIVED_CONDITIONS: {path}')
    with path.open(encoding='utf8') as f:
        for lineno,line in enumerate(f,1):
            if line.strip():yield lineno,json.loads(line)


def replay_condition_records(records,mask,ctr,*,representative_sets=None,threshold=None):
    # Yield only after independently checking the selected direction.
    for lineno,v in records:
        t=v.get('type')
        require(t in ('doubled','projected_nonrow','row_quotient'),f'Unknown condition type {t} line {lineno}')
        if representative_sets is not None:
            side=v.get('side'); field='a' if t=='doubled' else 'p'
            require(side in representative_sets and isinstance(v.get(field),str),'ORBIT_CONDITION_SUPPORT_MISSING')
            support=int(v[field],16)
            require(support in representative_sets[side],'ORBIT_CONDITION_NOT_REPRESENTATIVE')
            if t=='doubled':require(support.bit_count()<=threshold//2,'ORBIT_DOUBLED_WEIGHT')
        if t=='doubled':
            require(any(in_affine(sp,mask) for sp in v['require_one_of_stabilizer_loci']),
                    f'UNSATISFIED_DOUBLED_CONDITION line {lineno}')
        elif t=='projected_nonrow':
            require(not in_affine(v['forbidden_affine_equations'],mask),
                    f'NONROW_LOGICAL_WITNESS line {lineno}')
        else:
            if in_affine(v['zero_syndrome_locus'],mask):
                require(any(in_affine(sp,mask) for sp in v['stabilizer_union_loci']),
                        f'UNABSORBED_ROW_QUOTIENT line {lineno}')
        ctr[t]+=1
        yield lineno,v


def conditions_audit(path,mask,*,representative_sets=None,threshold=None):
    ctr=collections.Counter()
    for _ in replay_condition_records(iter_condition_records(path),mask,ctr,representative_sets=representative_sets,threshold=threshold):
        pass
    return dict(ctr)


def row_basis_coverage_audit(path, model, threshold, *, _records=None, groups=None):
    """Audit basis-reduced row-quotient records independently of the A solver.

    The emitted tests for each (side,p,R) must be eta=0 plus exactly a
    basis of ker(B_opp restricted to supp(p)). This checks that replacing
    all 2**nullity local words by dimension+1 tests did not omit a generator.
    Legacy records without 'quotient_test' remain replayable.
    """
    require(path.is_file(), f'NO_DERIVED_CONDITIONS: {path}')
    def syndrome(col,mask):
        value=0
        while mask:
            low=mask&-mask
            value ^= col[low.bit_length()-1]
            mask ^= low
        return value
    # Private, per-audit caches; no disk or cross-run trust. The base row
    # spaces depend on side, not on p, R, or eta.
    row_bases={}
    last_support=None
    last_dim=None
    n=model['n']
    checked=0
    old_count=0
    seen_groups = set() if groups is None else groups
    current=None
    etas=[]
    reported_dim=None
    def close_group():
        nonlocal checked,last_support,last_dim
        if current is None:return
        side,p,R=current
        Bopp=model['colsB']['Z' if side=='X' else 'X']
        require(0<p<(1<<n) and 0<=R<(1<<n),'ROW_QUOTIENT_SUPPORT_OUT_OF_RANGE')
        require((p&R)==0 and p.bit_count()+2*R.bit_count()<=threshold,
                'ROW_QUOTIENT_INVALID_SUPPORT_WEIGHT')
        if last_support!=(side,p):
            if side not in row_bases:
                row_bases[side]=echelon_basis(model['B'+side])
            require(in_rowspace(row_bases[side],p),'ROW_QUOTIENT_P_NOT_IN_ROW_SPACE')
            require(syndrome(Bopp,p)==0,'ROW_QUOTIENT_INVALID_BASE_KERNEL')
            S=[]; v=p
            while v:
                bit=v&-v; v^=bit; S.append(bit.bit_length()-1)
            last_dim=len(S)-basis_rank(Bopp[j] for j in S)
            last_support=(side,p)
        d=last_dim
        require(reported_dim==d,'ROW_QUOTIENT_NULLITY_MISMATCH')
        require(len(etas)==d+1 and len(set(etas))==d+1 and 0 in etas,
                'ROW_QUOTIENT_BASIS_INCOMPLETE')
        basis=[v for v in etas if v]
        require(all(0<v<(1<<n) and (v&~p)==0 for v in basis),'ROW_QUOTIENT_BASIS_OUTSIDE_SUPPORT')
        require(all(syndrome(Bopp,v)==0 for v in basis),
                'ROW_QUOTIENT_BASIS_NOT_IN_KERNEL')
        require(basis_rank(basis)==d,'ROW_QUOTIENT_BASIS_DEPENDENT')
        checked+=1
    records=iter_condition_records(path) if _records is None else _records
    for lineno,rec in records:
        if rec.get('type')!='row_quotient':
            close_group();current=None;etas=[];reported_dim=None
            continue
        if rec.get('quotient_test') is None:
            # Original exhaustive-eta format; its validity remains
            # covered by the legacy conditions_audit replay.
            close_group();current=None;etas=[];reported_dim=None
            old_count+=1
            continue
        require(rec.get('quotient_test')=='particular_plus_local_kernel_basis',
                f'UNKNOWN_QUOTIENT_TEST line {lineno}')
        side=rec.get('side')
        require(side in ('X','Z'),f'INVALID_ROW_SIDE line {lineno}')
        key=(side,int(rec['p'],0),int(rec['R'],0))
        if current!=key:
            close_group()
            require(key not in seen_groups,'ROW_QUOTIENT_DUPLICATE_GROUP')
            seen_groups.add(key)
            current=key;etas=[]
            reported_dim=int(rec['local_kernel_dimension'])
        else:
            require(int(rec['local_kernel_dimension'])==reported_dim,
                    'ROW_QUOTIENT_INCONSISTENT_DIMENSION')
        etas.append(int(rec['local_kernel_z'],0))
    close_group()
    return {'basis_groups_checked':checked,'legacy_eta_records':old_count}


def combined_conditions_audit(path,model,threshold,mask,*,representative_sets=None,groups=None):
    """One streaming parse; both independent checks run on every record."""
    ctr=collections.Counter()
    records=replay_condition_records(iter_condition_records(path),mask,ctr,
                representative_sets=representative_sets,threshold=threshold)
    coverage=row_basis_coverage_audit(path,model,threshold,_records=records,groups=groups)
    return dict(ctr),coverage


def verify(input_path,run_dir):
    """Raises on any missing, mismatched or incomplete stage. Never asserts d>=14 from a partial A."""
    import apm_construct as A
    import apm_d14_condition_solver as S
    import apm_kernel_catalog as K
    input_path=pathlib.Path(input_path)
    run_dir=pathlib.Path(run_dir)
    raw=read_json(input_path)
    P,g,dirs,family,config=A.make_spec(raw)
    target=int(raw.get('target_distance',14))
    require(target in (10,12,14,16,18,20),'UNSUPPORTED_DISTANCE_GOAL')
    threshold=target-2
    base_w=max(12,threshold)
    identity=A.digest({'version':A.VERSION,'config':config,'target_distance':target})
    require((run_dir/'INPUT_SHA256.txt').is_file(),'MISSING_RUN_IDENTITY')
    require((run_dir/'INPUT_SHA256.txt').read_text(encoding='utf8').strip()==identity,'INPUT_ID_MISMATCH')
    res=read_json(run_dir/'result.json')
    require(res.get('status')=='CONSTRUCTED_BY_THEOREM',
            f'NO_POSITIVE_CANDIDATE: status={res.get("status")} stage={res.get("stage")}')
    require(res.get('input_sha256')==identity,'RESULT_INPUT_MISMATCH')
    require(res.get('target_distance')==target,'RESULT_TARGET_MISMATCH')
    require(res.get('analysis_weight_threshold')==threshold,'RESULT_THRESHOLD_MISMATCH')
    d=read_json(run_dir/'seed_nogo_D_report.json')
    require(str(d.get('status','')).startswith('UNDECIDED'),'STAGE_D_MUST_NOT_CERTIFY_NO_GO')
    z=int(res['direction_mask'])
    require(0<=z < (1<<len(dirs)),'DIRECTION_OUT_OF_RANGE')
    expected=A.changed(g,P,dirs,z)
    require(expected==res.get('improved_coefficients'),'B_COEFFICIENT_MISMATCH')
    require(res.get('seed')==g,'B_SEED_MISMATCH')
    require(res.get('modification_family')==family,'B_FAMILY_MISMATCH')
    valid=A.try_seed_valid(expected,P)
    require(valid['ABC'],'ABC_INVALID_CANDIDATE')
    model=S.parse_model(config)
    require(model['css_space'] is not None,'NO_CSS_SPACE')
    require(in_affine([(m,b) for _,m,b in model['css_space'].eqs],z), 'SELECTED_MASK_NOT_IN_AFFINE_CSS')

    # Reconstruct root matrix domain from the supplied seed and re-verify every
    # rooted artifact including its hash and syndrome/independence conditions.
    previous=read_json(run_dir/'base_kernel'/'APM_KERNEL_CATALOG_REPORT.json')
    require(previous.get('max_weight')==base_w,'WRONG_BASE_CATALOG_WEIGHT')
    checked=K.run(config,run_dir/'base_kernel',w=base_w,export_only=True,
                  workers=1,progress_every=0,
                  max_composed_words=previous.get('max_composed_words'))
    require(checked['status']=='PASS_COMPLETE_P_HALF_KERNEL_CATALOG',
            'INCOMPLETE_BASE_ROOTS' )
    require(checked['root_counts']=={'X':model['n'],'Z':model['n']},'INCOMPLETE_ROOT_COUNTS')
    cat_path=run_dir/'base_kernel'/'APM_COMPLETE_KERNEL_CATALOG.json'
    require(digest_bytes(cat_path)==res.get('catalog_sha256'),'BASE_CATALOG_SHA_MISMATCH')
    proof=read_json(run_dir/'algebraic_conditions_result.json')
    require(proof.get('status')=='COMPLETE_ALGEBRAIC_CONDITIONS','A_NOT_COMPLETE')
    require(proof.get('base_catalog_sha256')==res.get('catalog_sha256'),'A_CATALOG_SHA_MISMATCH')
    require(proof.get('input_sha256')==identity,'A_INPUT_MISMATCH')
    require(proof.get('target_distance')==target,'A_TARGET_MISMATCH')
    require(proof.get('analysis_weight_threshold')==threshold,'A_THRESHOLD_MISMATCH')
    require(proof.get('local_quotient_method')==res.get('local_quotient_method'),
            'A_B_QUOTIENT_METHOD_MISMATCH')
    safe=proof['safe_affine_spaces']
    require(any(in_affine(sp['equations'],z) for sp in safe),'B_MASK_NOT_IN_A_SAFE_PIECE')
    if base_w >= 14:
        from apm_split_retry_support import audited_catalog, checked_groups
        counters = proof.get('conditions_processed', {})
        require(counters == res.get('conditions_processed'), 'A_B_STATS_MISMATCH')
        orbit = proof.get('obstacle_orbits')
        require(orbit == res.get('obstacle_orbits'), 'A_B_ORBIT_MISMATCH')
        with audited_catalog(cat_path, model, config, threshold, orbit, run_dir,
                             column_builder=column_builder,
                             verify_geometry=verify_orbit_geometry) as (membership, counts):
            require(proof.get('active_catalog_counts') == counts, 'ORBIT_FULL_COUNTS_MISMATCH')
            if orbit is None:
                require(counters.get('p_checked', -1) == sum(counts.values()),
                        'A_DID_NOT_PROCESS_EVERY_BASE_SUPPORT')
            else:
                require(counters.get('p_checked', 0) == sum(v['representatives'] for v in orbit['counts'].values()),
                        'A_DID_NOT_PROCESS_EVERY_ORBIT_REPRESENTATIVE')
                require(counters.get('doubled_y', 0) == sum(v['doubled_representatives'] for v in orbit['counts'].values()),
                        'A_DID_NOT_PROCESS_EVERY_DOUBLED_ORBIT_REPRESENTATIVE')
            with checked_groups(run_dir) as groups:
                replay, quotient_basis_audit = combined_conditions_audit(
                    run_dir / 'derived_conditions.jsonl', model, threshold, z,
                    representative_sets=membership, groups=groups,
                )
    else:
        catalog=read_json(cat_path)
        for side in ('X','Z'):
            opposite='Z' if side=='X' else 'X'
            bcol=column_builder(g,P//2,opposite)
            observed=set()
            for support in catalog[side]:
                require(1<=len(support)<=base_w and len(set(support))==len(support),
                        f'INVALID_BASE_SUPPORT_{side}')
                require(all(0<=j<len(bcol) for j in support),f'OUT_OF_RANGE_BASE_SUPPORT_{side}')
                key=tuple(sorted(support))
                require(key not in observed,f'DUPLICATE_BASE_SUPPORT_{side}')
                observed.add(key)
                syn=0
                for j in support:syn ^= bcol[j]
                require(syn==0,f'BASE_SUPPORT_SYNDROME_NONZERO_{side}')
        counters=proof.get('conditions_processed',{})
        require(counters==res.get('conditions_processed'),'A_B_STATS_MISMATCH')
        orbit=proof.get('obstacle_orbits')
        require(orbit==res.get('obstacle_orbits'),'A_B_ORBIT_MISMATCH')
        representative_sets=None
        if orbit is not None:
            representative_sets={}
            counts=audit_obstacle_orbits(config,catalog,threshold,orbit,representative_sets=representative_sets)
            require(proof.get('active_catalog_counts')=={side:v['full'] for side,v in counts.items()},'ORBIT_FULL_COUNTS_MISMATCH')
            require(counters.get('p_checked',0)==sum(v['representatives'] for v in counts.values()),'A_DID_NOT_PROCESS_EVERY_ORBIT_REPRESENTATIVE')
            require(counters.get('doubled_y',0)==sum(v['doubled_representatives'] for v in counts.values()),'A_DID_NOT_PROCESS_EVERY_DOUBLED_ORBIT_REPRESENTATIVE')
        else:
            require(counters.get('p_checked',-1)==sum(
                len([v for v in catalog[side] if len(v)<=threshold]) for side in ('X','Z')),
                    'A_DID_NOT_PROCESS_EVERY_BASE_SUPPORT')
        replay,quotient_basis_audit=combined_conditions_audit(run_dir/'derived_conditions.jsonl',model,threshold,z,representative_sets=representative_sets)
    for type_name, count_name in [('doubled','doubled_y'),
                                  ('projected_nonrow','nonrow_obstructions'),
                                  ('row_quotient','row_quotient_conditions')]:
        require(replay.get(type_name,0)==counters.get(count_name,0),
                f'CONDITION_RECORD_COUNT_MISMATCH_{type_name}')
    physical=matrix_audit(expected,P)
    result={'result':'PASS_CONDITIONAL_C_CERTIFICATE_AUDIT',
            'meaning':'Condition replay + complete-root artifact audit + independent full physical CSS/girth/rank',
            'scope':f'J=3 L=12 P={P} target d>={target}, specified coefficient family',
            'target_distance':target,'analysis_weight_threshold':threshold,
            'input_sha256':identity, 'direction_mask':z,'modification_family':family,
            'physical_matrix':physical,'root_counts':checked['root_counts'],
            'base_catalog_sha256':checked['catalog_sha256'],
            'affine_safe_pieces':len(safe), 'affine_conditions_checked':replay,
            'local_quotient_basis_audit':quotient_basis_audit,
            'obstacle_orbits':orbit,
            'limitations':['Proof is conditional on correctness of the rooted circuit enumeration and symbolic affine/quotient derivation.',
                           'This audit independently replays generated conditions but does not independently re-derive every condition.',
                           'This is not a separate full-P minimum-distance search.']}
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',required=True,type=pathlib.Path)
    p.add_argument('--out',required=True,type=pathlib.Path)
    args=p.parse_args()
    try:
        r=verify(args.input,args.out)
    except (ValueError,KeyError,AssertionError) as exc:
        r={'result':'NOT_CERTIFIED','reason':str(exc)}
    path=args.out/'C_independent_audit.json'
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(r,ensure_ascii=False,indent=2))
    print('C_REPORT='+str(path))

if __name__=='__main__':main()
