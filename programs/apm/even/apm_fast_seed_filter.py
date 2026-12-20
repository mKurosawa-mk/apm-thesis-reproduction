#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sound early no-go sieve for fixed J=3,L=12,P=192, +P/2 direction family.

Only mathematical identities are reused. Every low-weight support is computed
from the supplied seed's B matrices, with independent, domain-hashed root files.

Every early rejection is NECESSARY-CONDITION based, and therefore valid without
W12 completeness. A surviving seed is UNDECIDED, never certified as possible.
"""
from __future__ import annotations
import argparse, collections, json, pathlib, time
import apm_d14_condition_solver as S
import apm_kernel_catalog as R
import apm_seed_projection as P
import apm_projected_lift as LIFT
import apm_fiber_lift as FIBER

VERSION='APM_FAST_SEED_SIEVE_v6_nonperiodic_fiber_lift'


def rank_of_quotient_witnesses(words, rows):
    """Independent cosets [a] in F2^n / Row(B). Return witness list.

    Spanning independent lowweight cosets uses only kernels of the opposite B.
    If their rank exceeds nullity(B^T), any +P/2 choice fails doubled D(a).
    """
    c=S.row_basis(rows)
    q={}
    witnesses=[]
    for w in sorted(set(words),key=lambda x:(x.bit_count(),x)):
        v=S.reduce(w,c)
        for p in sorted(q, reverse=True):
            if v>>p & 1:v^=q[p]
        if v:
            q[v.bit_length()-1]=v
            witnesses.append(w)
    return witnesses


def doubled_necessary_space(model,words_by_side):
    """Exact necessary affine condition for p=0, D(a) lowweight hazards.

    The safe family is a superset of truly distance>=14 directions.
    A void returned family PROVES impossibility inside the given toggle family.
    """
    safe=[] if model['css_space'] is None else [model['css_space']]
    details=[]
    if not safe:return safe,details
    for side in ('X','Z'):
        C=S.row_basis(model['B'+side]); rows=model['B'+side]
        deps=S.dependencies(rows)
        if len(deps)>15:
            details.append({'side':side,'reason':'SKIPPED_K_DIMENSION_GT_15',
                            'nullity':len(deps),'sound_for_negative':True})
            continue
        K=S.pow2_span(deps,hard_limit=15)
        for a in sorted(set(words_by_side[side]),key=lambda x:(x.bit_count(),x)):
            if 2*a.bit_count()>S.THRESHOLD:continue
            loci=[]
            for k in K:
                base=S.reduce(a ^ S.rowsum(model['T'+side+'0'],k),C)
                effect=[S.reduce(S.rowsum(mat,k),C) for mat in model['T'+side+'d']]
                loc=S.locus_for_vector(base,effect,0,model['s'])
                if loc is not None:loci.append(loc)
            safe=S.intersect_union(safe,loci)
            details.append({'side':side,'w':a.bit_count(),'a':hex(a),'stabilizer_loci':len(loci),
                            'remaining_affine_pieces':len(safe)})
            if not safe:return [],details
    return safe,details


def collect_verified(config,folder,w):
    model=S.parse_model(config);cases=R.cases_for_model(model)
    counters={};wordsets={};circuits={}
    for side in ('X','Z'):
        arr=[];completed=0
        for root in range(model['n']):
            f=R.rooted_path(folder,side,root)
            if f.is_file():
                entry=R.verify_entry(f,side,root,cases[side],w)
                arr.extend(entry['supports']);completed+=1
        circuits[side]=len(arr)
        wordsets[side]=R.compose_small_kernels(arr,w)
        counters[side]=completed
    return wordsets,counters,circuits


def screen_config(config,run_dir,*,workers=6,roots=0,weights=(6,8),seconds_limit=4,
                  progress_every=100,skip_symbolic=False,max_w8_words=64,skip_projection=False,
                  skip_projected_lifts=False,projected_max_words=2000,
                  skip_fiber_lifts=False,fiber_corrections=1,
                  fiber_max_bases=100000,fiber_max_lifts=2000):
    """Safe negative screening; positive claims are deliberately impossible.

    roots=0 means all n roots per side. Restricting roots still permits valid
    negatives but not a claim that all low-weight obstructions were exhausted.
    """
    t0=time.monotonic();target=pathlib.Path(run_dir)/'fast_seed_filter'
    target.mkdir(parents=True,exist_ok=True)
    model=S.parse_model(config)
    if model['css_space'] is None:
        result={'status':'IMPOSSIBLE_CSS_IN_SPECIFIED_TOGGLE_FAMILY',
                'proof':'CSS affine equations are inconsistent', 'version':VERSION}
        S.atomic_checkpoint(target/'FAST_SCREEN_RESULT.json',result)
        return result
    if not model['seed_config'] or tuple(model['seed_config'][x] for x in ('J','L','P'))!=(3,12,192):
        raise ValueError('This seed sieve requires J=3,L=12,P=192')
    if workers<1 or seconds_limit<0 or roots<0 or roots>model['n'] or max_w8_words<1 or projected_max_words<1:
        raise ValueError('Invalid workers / root time / root count')
    # Checkpoint integrity is provided by rooted.run's B-column domain SHA256.
    record={'version':VERSION,'status':'UNDECIDED_FAST_SCREEN',
            'seed_orbit_invariants':P.orbit_signature(config),
            'input_config_sha256':R.packed_sha(config),
            'B_domain_sha256':{side:R.cases_for_model(model)[side]['hash'] for side in ('X','Z')},
            'distance_claim':'NONE','scope':'Specified CSS-compatible +96 toggle family only',
            'early_no_go_is_valid_without_complete_W12':True,
            'root_counts':{},'witnesses':{},'weight_levels_completed':[],
            'max_w8_words_per_side':max_w8_words,
            'limitations':['Positive d>=14 requires complete W12 rooted catalog and all nonrow/quotient conditions.',
                           'Conditions A/B/C are not established by this filter.']}
    # V5 preliminary stage: enumerate quotient kernels INDEPENDENTLY of root
    # catalogs. Periodic lifts are checked against the ORIGINAL opposite B.
    final_words={'X':set(),'Z':set()}
    projected_words={'X':set(),'Z':set()}
    if not skip_projected_lifts:
        print('PROJECTED_LIFT_STAGE=START MODS=48,32,96',flush=True)
        proj_lifts,projected_words=LIFT.discover_lifts(model,
            mods=(48,32,96),max_base_weight=8,
            max_kernels_per_mod=projected_max_words)
        # Keep only a compact summary in the main report; complete candidate
        # lists go into a separately checksummed input-seed-specific JSON.
        lift_path=target/'PROJECTED_LIFT_RESULT.json'
        LIFT_HASH=R.packed_sha({'config':config,'model_B_hashes':record['B_domain_sha256']})
        proj_lifts['input_domain_sha256']=LIFT_HASH
        S.atomic_checkpoint(lift_path,proj_lifts)
        record['projected_lift_stage']={
            'report':str(lift_path),'status':proj_lifts['status'],
            'projection_catalogs':proj_lifts['projection_catalogs'],
            'lift_counts':proj_lifts['lift_counts'],
            'elapsed_seconds':proj_lifts['elapsed_seconds']}
        print('PROJECTED_LIFT_COUNTS='+json.dumps(proj_lifts['lift_counts']),flush=True)
        for side in ('X','Z'):final_words[side].update(projected_words[side])
        if not skip_fiber_lifts:
            print('FIBER_LIFT_STAGE=START MODS=48,32,24 CORRECTIONS='+str(fiber_corrections),flush=True)
            fiber_result,fiber_words=FIBER.discover_fiber_lifts(model,
                mods=(48,32,24),max_base_weight=8,correction_pairs=fiber_corrections,
                max_projected_words=projected_max_words,max_bases_per_mod=fiber_max_bases,
                max_lifts_per_mod=fiber_max_lifts)
            fiber_result['input_domain_sha256']=LIFT_HASH
            fiber_path=target/'FIBER_LIFT_RESULT.json'
            S.atomic_checkpoint(fiber_path,fiber_result)
            record['fiber_lift_stage']={
                'report':str(fiber_path),'status':fiber_result['status'],
                'projection_catalogs':fiber_result['projection_catalogs'],
                'lift_counts':fiber_result['lift_counts'],
                'elapsed_seconds':fiber_result['elapsed_seconds'],
                'correction_pairs':fiber_corrections}
            print('FIBER_LIFT_COUNTS='+json.dumps(fiber_result['lift_counts']),flush=True)
            for side in ('X','Z'):
                projected_words[side].update(fiber_words[side])
                final_words[side].update(fiber_words[side])
        # The lifted base words of weight <=6 give low-weight doubled logical
        # hazards independent of the full physical root catalog.
        prelim=P.certify_projected_doubled_nogo(model,{
            side:[v for v in projected_words[side] if v.bit_count()<=6]
            for side in ('X','Z')})
        record['early_projected_lift_nogo']=prelim
        if prelim['status'] in ('IMPOSSIBLE_PROJECTION_ENVELOPE',
                                'IMPOSSIBLE_PROJECTED_RANK_CAPACITY'):
            record.update(status=prelim['status'],proof=prelim['proof'],
                          failing_side=prelim['failing_side'],
                          projection_witness=prelim['witness'],
                          elapsed_seconds=round(time.monotonic()-t0,2),
                          projection_certificate_source='VERIFIED_PROJECTED_LIFTS_MIXED')
            S.atomic_checkpoint(target/'FAST_SCREEN_RESULT.json',record)
            print('FAST_SCREEN='+record['status']+' FROM=PROJECTED_LIFT',flush=True)
            return record
        early_safe,early_details=doubled_necessary_space(model,projected_words)
        record['projected_lift_doubled_affine_pieces']=len(early_safe)
        if not early_safe:
            record.update(status='IMPOSSIBLE_PROJECTED_LIFT_AFFINE',
                proof='All CSS-compatible directions fail exact doubled stabilizer conditions for verified lifted kernels',
                last_doubled_obstruction=early_details[-1],
                elapsed_seconds=round(time.monotonic()-t0,2))
            S.atomic_checkpoint(target/'FAST_SCREEN_RESULT.json',record)
            print('FAST_SCREEN='+record['status']+' FROM=PROJECTED_LIFT',flush=True)
            return record
        # Weight-8 physical lifts may produce NON-DOUBLED lowweight logical
        # obstructions. Merely finding these kernels is NEVER a no-go.
        if not skip_symbolic:
            selected={side:[list(S.bit_positions(x)) for x in sorted(
                          (v for v in projected_words[side] if v.bit_count()==8))[:max_w8_words]]
                      for side in ('X','Z')}
            record['projected_lift_w8_symbolic_input_counts']={side:len(selected[side]) for side in ('X','Z')}
            if any(selected.values()):
                try:
                    symbolic=S.report_for(dict(config,catalog=selected,catalog_complete=False,
                                              catalog_verified_by_program=False),
                                          'given',progress_every=0)
                except RuntimeError as exc:
                    if 'Kernel dimension' not in str(exc):raise
                    record['projected_lift_w8_symbolic_skipped_resource_limit']=str(exc)
                else:
                    record['projected_lift_w8_symbolic_conditions']=symbolic['conditions_processed']
                    record['projected_lift_w8_affine_pieces']=symbolic.get('safe_affine_pieces')
                    if symbolic['status']=='IMPOSSIBLE_IN_SPECIFIED_AFFINE_FAMILY':
                        record.update(status='IMPOSSIBLE_PROJECTED_LIFT_W8_SYMBOLIC',
                            proof='Verified periodic lifted W8 kernel words yield an unsatisfiable complete avoidance condition for all CSS directions',
                            elapsed_seconds=round(time.monotonic()-t0,2))
                        S.atomic_checkpoint(target/'FAST_SCREEN_RESULT.json',record)
                        print('FAST_SCREEN='+record['status']+' FROM=PROJECTED_LIFT_W8',flush=True)
                        return record
    for w in weights:
        if w not in (6,8):raise ValueError('Fast stages must be 6 or 8')
        folder=target/f'W{w}'
        print(f'FAST_SCREEN_STAGE=W{w} ROOTS={roots or model["n"]} WORKERS={workers}',flush=True)
        run=R.run(config,folder,w=w,workers=workers,root_count=roots,
                  seconds_limit=seconds_limit,progress_every=max(1,progress_every))
        words,counts,circuits=collect_verified(config,folder,w)
        record['root_counts'][f'W{w}']=counts
        record['circuit_counts_W'+str(w)]=circuits
        record['word_counts_W'+str(w)]={side:len(words[side]) for side in ('X','Z')}
        if all(counts[side]==model['n'] for side in ('X','Z')):record['weight_levels_completed'].append(w)
        for side in ('X','Z'):final_words[side].update(words[side])
        # Rank obstruction: if dim span([ker B_opp small words] mod Row B_side)
        # > dim ker(B_side^T), no T(e) can absorb all doubled lowweight words.
        for side in ('X','Z'):
            small=[x for x in final_words[side] if 2*x.bit_count()<=S.THRESHOLD]
            witness=rank_of_quotient_witnesses(small,model['B'+side])
            bound=len(S.dependencies(model['B'+side]))
            record['witnesses'][side]={'independent_quotient_rank':len(witness),
                'max_stabilizer_quotient_rank':bound,'independent_coset_witnesses':[hex(x) for x in witness[:bound+1]]}
            if len(witness)>bound:
                record.update(status='IMPOSSIBLE_DOUBLED_QUOTIENT_RANK',
                    proof='Independent cosets from doubled lowweight ker(B_opposite) exceed dim ker(B_side^T)',
                    failing_side=side,elapsed_seconds=round(time.monotonic()-t0,2))
                S.atomic_checkpoint(target/'FAST_SCREEN_RESULT.json',record)
                print('FAST_SCREEN='+record['status']+' SIDE='+side,flush=True)
                return record
        # Necessary low-weight doubling test on the mod48/mod96 projections.
        # Uses freshly VERIFIED words and a direction-uniform row-space envelope.
        # It is weaker than exact affine doubling but often much cheaper.
        if not skip_projection:
            proj=P.certify_projected_doubled_nogo(model,
                {side:[x for x in final_words[side] if x.bit_count()<=6] for side in ('X','Z')})
            record['projection_nogo']=proj
            if proj['status'] in ('IMPOSSIBLE_PROJECTION_ENVELOPE','IMPOSSIBLE_PROJECTED_RANK_CAPACITY'):
                record.update(status=proj['status'],
                              proof=proj['proof'],
                              failing_side=proj['failing_side'],
                              projection_witness=proj['witness'],
                              elapsed_seconds=round(time.monotonic()-t0,2))
                S.atomic_checkpoint(target/'FAST_SCREEN_RESULT.json',record)
                print('FAST_SCREEN='+record['status']+' SIDE='+proj['failing_side']+
                      ' MOD='+str(proj['failing_mod']),flush=True)
                return record
        # Additional exact necessary condition, no assignment/distance search.
        safe,doubled_details=doubled_necessary_space(model,final_words)
        record['doubled_conditions_processed']=len(doubled_details)
        record['doubled_word_witnesses']={side:[hex(v) for v in sorted(final_words[side])
                if 2*v.bit_count()<=S.THRESHOLD] for side in ('X','Z')}
        record['doubled_affine_pieces']=len(safe)
        if not safe:
            record.update(status='IMPOSSIBLE_DOUBLED_AFFINE_CONDITIONS',
                proof='No CSS-compatible direction absorbs all observed doubled lowweight words',
                last_doubled_obstruction=doubled_details[-1],
                elapsed_seconds=round(time.monotonic()-t0,2))
            S.atomic_checkpoint(target/'FAST_SCREEN_RESULT.json',record)
            print('FAST_SCREEN='+record['status'],flush=True)
            return record
        if not skip_symbolic and w>=8:
            # Only weight-8 words enter this stage: 8+2|R|<=12, hence |R|<=2.
            # W<=6 projected roots can entail expensive |R|=3 searches; those
            # are deferred to the standard full solver. This is a necessary
            # subset of all conditions, so an empty result proves no-go.
            selected={side:[list(S.bit_positions(x)) for x in sorted(
                            (y for y in final_words[side] if y.bit_count()==8),
                            key=lambda y:(y.bit_count(),y))[:max_w8_words]]
                            for side in ('X','Z')}
            model_data=dict(config,catalog=selected,catalog_complete=False,
                            catalog_verified_by_program=False)
            record['w8_input_word_counts']={side:len(selected[side]) for side in ('X','Z')}
            try:
                symbolic=S.report_for(model_data,'given',progress_every=0)
            except RuntimeError as exc:
                if 'Kernel dimension' not in str(exc):raise
                record['w8_symbolic_skipped_resource_limit']=str(exc)
            else:
                record['w8_projected_conditions']=symbolic['conditions_processed']
                record['w8_affine_pieces']=symbolic.get('safe_affine_pieces')
                if symbolic['status']=='IMPOSSIBLE_IN_SPECIFIED_AFFINE_FAMILY':
                    record.update(status='IMPOSSIBLE_W8_SYMBOLIC_AVOIDANCE',
                        proof='Observed W8 logical obstructions alone exclude all CSS-compatible directions',
                        elapsed_seconds=round(time.monotonic()-t0,2))
                    S.atomic_checkpoint(target/'FAST_SCREEN_RESULT.json',record)
                    print('FAST_SCREEN='+record['status'],flush=True)
                    return record
        record['elapsed_seconds']=round(time.monotonic()-t0,2)
        S.atomic_checkpoint(target/'FAST_SCREEN_RESULT.json',record)
    record['status']='UNDECIDED_FAST_SCREEN'
    record['note']='No quick necessary-condition contradiction found. Proceed with original W12 solver.'
    S.atomic_checkpoint(target/'FAST_SCREEN_RESULT.json',record)
    print('FAST_SCREEN=UNDECIDED_FAST_SCREEN',flush=True)
    return record


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seed',type=pathlib.Path,required=True)
    p.add_argument('--run-dir',type=pathlib.Path,required=True)
    p.add_argument('--workers',type=int,default=6)
    p.add_argument('--roots',type=int,default=0,help='0 = all roots; partial is safe only for negative claims')
    p.add_argument('--seconds-limit',type=int,default=4)
    p.add_argument('--weights',choices=['6','6,8'],default='6,8')
    p.add_argument('--skip-w8-symbolic',action='store_true')
    p.add_argument('--skip-projection',action='store_true',help='Disable mod48/mod96 necessary prefilter for A/B comparison')
    p.add_argument('--max-w8-words',type=int,default=64,help='W8 words per side for symbolic pre-screen; default 64')
    p.add_argument('--skip-projected-lifts',action='store_true',help='Disable v5 independent mod48/mod32/mod96 quotient kernel enumeration')
    p.add_argument('--projected-max-words',type=int,default=2000,help='Cap quotient kernel discoveries per modulus and side (sound even if capped)')
    p.add_argument('--skip-fiber-lifts',action='store_true',help='Use only the v5 canonical periodic lifts')
    p.add_argument('--fiber-corrections',type=int,choices=(0,1,2),default=1,
                   help='Number of same-fiber even correction pairs; 2 may be costly')
    p.add_argument('--fiber-max-bases',type=int,default=100000,
                   help='Maximum minimal fiber placements checked per modulus and side')
    p.add_argument('--fiber-max-lifts',type=int,default=2000,
                   help='Maximum nonperiodic physical witnesses per modulus and side')
    a=p.parse_args()
    import apm_fixed192 as F
    conf=F.prepare(a.seed,a.run_dir)
    pre=F.precheck(conf)
    if not pre['css_satisfiable_some_direction']:
        print('FAST_SCREEN='+pre['classification']);return
    print('MOD96_ORBIT_SHA='+P.orbit_signature(conf)['mod96_sha256'],flush=True)
    result=screen_config(conf,a.run_dir,workers=a.workers,roots=a.roots,
                         weights=tuple(int(x) for x in a.weights.split(',')),
                         seconds_limit=a.seconds_limit,
                         skip_symbolic=a.skip_w8_symbolic,max_w8_words=a.max_w8_words,
                         skip_projection=a.skip_projection,
                         skip_projected_lifts=a.skip_projected_lifts,
                         projected_max_words=a.projected_max_words,
                         skip_fiber_lifts=a.skip_fiber_lifts,
                         fiber_corrections=a.fiber_corrections,
                         fiber_max_bases=a.fiber_max_bases,
                         fiber_max_lifts=a.fiber_max_lifts)
    print('RESULT='+result['status'])
    print('REPORT='+str(a.run_dir/'fast_seed_filter'/'FAST_SCREEN_RESULT.json'))

if __name__=='__main__':main()
