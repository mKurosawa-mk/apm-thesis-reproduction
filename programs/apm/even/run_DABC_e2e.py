#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Resumable D->A->B->C integration run, with fail-closed C audit."""
from __future__ import annotations
import argparse,json,pathlib,subprocess,sys,traceback
from verify_C_independent import verify

def main(argv=None,*,_round_cache=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input',required=True,type=pathlib.Path)
    ap.add_argument('--out',required=True,type=pathlib.Path)
    ap.add_argument('--partial-doubled-certificate',type=pathlib.Path)
    ap.add_argument('--no-early-doubled',action='store_true')
    ap.add_argument('--a-engine',choices=('legacy','okada'),default='legacy')
    ap.add_argument('--structural-a',action='store_true',help='Provably safe topology pruning plus exact 2-column algebraic terminal closure in stage A')
    ap.add_argument('--symmetry-a',action='store_true',help='Use verified mod-P/2 translation orbit acceleration for A')
    ap.add_argument('--root-count',type=int,default=1,help='0 queues all 1152 roots per side')
    ap.add_argument('--start-root',type=int,default=None)
    ap.add_argument('--node-limit',type=int,default=1000000)
    ap.add_argument('--seconds-limit',type=float,default=60)
    ap.add_argument('--workers',type=int,default=2)
    ap.add_argument('--progress-every',type=int,default=20)
    ap.add_argument('--max-candidate-attempts',type=int,default=2048)
    ap.add_argument('--max-kernel-dim',type=int,default=12)
    ap.add_argument('--max-composed-words',type=int,default=None)
    ap.add_argument('--max-r-combinations',type=int,default=20000000)
    args=ap.parse_args(argv)
    target=int(json.loads(args.input.read_text(encoding='utf-8-sig')).get('target_distance',14))
    if target not in (10,12,14,16,18,20):ap.error('Supported goals: d=10/12/14/16/18/20; high targets experimental')
    cmd=[sys.executable,str(pathlib.Path(__file__).with_name('apm_construct.py')),
         '--input',str(args.input.resolve()),'--out',str(args.out.resolve()),
         '--stage','construct','--root-count',str(args.root_count),
         '--node-limit',str(args.node_limit),'--seconds-limit',str(args.seconds_limit),
         '--workers',str(args.workers),'--progress-every',str(args.progress_every),
         '--max-candidate-attempts',str(args.max_candidate_attempts),
         '--max-kernel-dim',str(args.max_kernel_dim)]
    if args.max_composed_words is not None:cmd+=['--max-composed-words',str(args.max_composed_words)]
    cmd+=['--max-r-combinations',str(args.max_r_combinations)]
    if args.start_root is not None:cmd += ['--start-root',str(args.start_root)]
    if args.symmetry_a:cmd += ['--symmetry-a']
    if args.structural_a:cmd += ['--structural-a']
    cmd += ['--a-engine',args.a_engine]
    if args.partial_doubled_certificate is not None:
        cmd += ['--partial-doubled-certificate',str(args.partial_doubled_certificate.resolve())]
    if args.no_early_doubled:
        cmd += ['--no-early-doubled']
    if _round_cache is None:
        exit_code=subprocess.run(cmd,check=False).returncode
    else:
        # Parent run_general_seed owns this live cache for exactly one seed.
        import apm_construct as A
        try:
            A.main(cmd[2:],_round_cache=_round_cache)
            exit_code=0
        except Exception:
            _round_cache.clear()
            traceback.print_exc()
            exit_code=1
    args.out.mkdir(parents=True,exist_ok=True)
    result_file=args.out/'result.json'
    if exit_code!=0 or not result_file.is_file():
        final={'status':'FAILED_TO_RUN','exit_code':exit_code}
    else:
        r=json.loads(result_file.read_text(encoding='utf8'))
        status=r['status']
        orbit_replay=None
        deferred=(r.get('partial_export_deferred') is True)
        from verify_partial_doubled import REASON as PARTIAL_DOUBLED
        if r.get('reason')==PARTIAL_DOUBLED:
            from verify_partial_doubled import verify as verify_partial
            try:
                if not (status=='NO_GO_CERTIFIED' and r.get('stage')=='A_B'):
                    raise ValueError('Invalid partial obstruction result')
                original=json.loads(args.input.read_text(encoding='utf-8-sig'))
                cert=json.loads((args.out/'partial_doubled_certificate.json').read_text(encoding='utf8'))
                verify_partial(original,cert)
            except (OSError,ValueError,KeyError,TypeError) as exc:
                status='UNDECIDED'
                r.update(reason=f'PARTIAL_PROOF_RECHECK_FAILED: {exc}')
        elif deferred:
            if not (status=='UNDECIDED' and r.get('stage')=='A' and
                    r.get('reason')=='BASE_KERNEL_CATALOG_INCOMPLETE' and
                    args.symmetry_a and args.a_engine=='okada' and target>=16 and
                    _round_cache is not None):
                raise ValueError('Invalid deferred partial state')
            orbit_replay={'result':'DEFERRED_PARTIAL_NOT_AUDITED',
                          'full_A_target_weight_complete':False,'full_A_W12_complete':False,
                          'not_a_distance_certificate':True,
                          'reason':'V3 partial export deferred; original independent audit required at completion'}
            (args.out/'A_orbit_independent_audit.json').write_text(
                json.dumps(orbit_replay,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
            print('V3_DEFERRED_PARTIAL_ORBIT_AUDIT',flush=True)
        elif args.symmetry_a and (args.out/'base_kernel'/'APM_TRANSLATION_SYMMETRY.json').exists():
            try:
                from audit_orbit_A import audit as independent_orbit_audit
                orbit_replay=independent_orbit_audit(args.input,args.out)
                (args.out/'A_orbit_independent_audit.json').write_text(
                    json.dumps(orbit_replay,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
            except Exception as exc:
                orbit_replay={'result':'FAILED_A_ORBIT_AUDIT',
                              'reason':f'{type(exc).__name__}: {exc}',
                              'full_A_W12_complete':False}
                (args.out/'A_orbit_independent_audit.json').write_text(
                    json.dumps(orbit_replay,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
        if status=='CONSTRUCTED_BY_THEOREM':
            try:
                if args.a_engine=='okada':
                    from apm_okada_A_adapter import verify_proof_package
                    from apm_construct import make_spec
                    original=json.loads(args.input.read_text(encoding='utf-8-sig'))
                    _,_,_,_,cfg=make_spec(original)
                    gate=verify_proof_package(cfg,args.out/'base_kernel',workers=args.workers,
                                              w=max(12,target-2),
                                              cache=_round_cache.get('proof_cache') if _round_cache is not None else None)
                    if gate['status']!='PASS_COMPLETE_PROOF_TREES':
                        raise ValueError('Stage A proof trees incomplete')
                if args.symmetry_a and (orbit_replay is None or
                                        not orbit_replay.get('full_A_target_weight_complete')):
                    raise ValueError('A_TRANSLATION_SYMMETRY_REPLAY_NOT_COMPLETE')
                cert=verify(args.input,args.out)
            except Exception as exc:
                cert={'result':'NOT_CERTIFIED','reason':f'{type(exc).__name__}: {exc}'}
            (args.out/'C_independent_audit.json').write_text(json.dumps(cert,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
            final={'status':'CONSTRUCTED_AND_C_AUDITED' if cert['result']=='PASS_CONDITIONAL_C_CERTIFICATE_AUDIT' else 'C_VERIFICATION_FAILED',
                   'stage':'C','construction_status':status,'C_report':'C_independent_audit.json',
                   'scope':f'conditional d>={target} on A root/affine proof engine',
                   'target_distance':target,'experimental_high_target':target>=16}
        elif status=='NO_GO_CERTIFIED':
            final={'status':'NO_GO_CERTIFIED','stage':r.get('stage'),'reason':r.get('reason','CERTIFIED_NOGO')}
        else:
            final={'status':'PENDING_OR_UNDECIDED','stage':r.get('stage'),
                   'reason':r.get('reason'), 'root_counts':r.get('root_counts'),
                   'no_positive_distance_certificate':True}
            if deferred:
                final.update(partial_export_deferred=True,root_counts_kind=r['root_counts_kind'],
                             orbit_coverage_counts=r['orbit_coverage_counts'],
                             canonical_roots_expected_per_side=r['canonical_roots_expected_per_side'])
    if args.symmetry_a and 'orbit_replay' in locals() and orbit_replay is not None:
        final['A_orbit_audit_result']=orbit_replay['result']
        final['A_orbit_audit_file']='A_orbit_independent_audit.json'
        if orbit_replay['result']=='FAILED_A_ORBIT_AUDIT':
            final={'status':'A_ORBIT_AUDIT_FAILED','stage':'A',
                   'reason':orbit_replay['reason'],'no_positive_distance_certificate':True,
                   'A_orbit_audit_file':'A_orbit_independent_audit.json'}
    (args.out/'DABC_pipeline_status.json').write_text(json.dumps(final,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('DABC_PIPELINE='+json.dumps(final,ensure_ascii=False))

if __name__=='__main__':main()
