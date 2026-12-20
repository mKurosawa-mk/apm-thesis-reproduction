#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""One-seed, fully resumable D/A/B/C constructor for J=3,L=12, target 10/12/14.

Every positive certificate is contingent on A's complete fresh rooted catalog,
all symbolic obstructions, and the independent C replay.  If A stops early,
this launcher resumes the SAME input-domain checkpoints and never reports a
positive distance bound.  Input seed may be ABC-valid or not; output always
states its scope (specified +P/2 coefficient family only).

Python 3.12 standard library; Windows ProcessPoolExecutor compatible.
"""
from __future__ import annotations
import argparse,hashlib,json,os,pathlib,subprocess,sys,time,traceback,contextlib
import apm_construct as A

FAMILY=('full_half','phase67_11bit','custom_half','translation_half')
SUCCESS='CONSTRUCTED_AND_C_AUDITED'
NEGATIVE='NO_GO_CERTIFIED'

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def write_json(path,obj):
    A.save(path,obj)

def load_and_normalize(path,params):
    doc=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(doc,dict):raise ValueError('Input JSON must be an object')
    # Accept both a bare seed {a,b,c,d} and the original full input schema.
    if 'seed' in doc:
        raw=dict(doc)
    elif all(k in doc for k in 'abcd'):
        raw={'seed':{k:doc[k] for k in 'abcd'}}
    else:raise ValueError('JSON must contain seed:{a,b,c,d} or bare {a,b,c,d}')
    raw['J']=int(params.J if params.J is not None else raw.get('J',3))
    raw['L']=int(params.L if params.L is not None else raw.get('L',12))
    raw['P']=int(params.P if params.P is not None else raw.get('P',192))
    requested=(params.target_distance if getattr(params,'target_distance',None) is not None
               else raw.get('target_distance',14))
    raw['target_distance']=int(requested)
    if raw['target_distance'] not in (10,12,14,16,18,20):
        raise ValueError('Targets supported: 10,12,14,16,18,20. d>=16 is experimental.')
    if params.family is not None:
        raw['modification_family']=params.family
        if params.family!='custom_half':raw.pop('directions',None)
    elif 'modification_family' not in raw:
        raw['modification_family']='custom_half' if 'directions' in raw else ('translation_half' if raw['P']%4 else 'full_half')
    # Remove any catalog and prior proof data, even if provided in the input:
    # every seed's mathematical data must be freshly regenerated.
    for key in ('catalog','catalog_complete','catalog_verified_by_program','catalog_provenance',
                'safe_masks','obstructions','certificates','prior_results'):
        raw.pop(key,None)
    if raw['J']!=3 or raw['L']!=12:
        raise ValueError('This implementation supports exactly J=3,L=12; no claim for other J,L')
    if raw['P']<4 or raw['P']%2:
        raise ValueError('P must be even and >=4')
    A.make_spec(raw)
    return raw

def state(out,source,inputhash,roundno,overall,status,reason=None,extra=None):
    goal=14
    if (out/'input_normalized.json').is_file():
        try:goal=int(json.loads((out/'input_normalized.json').read_text(encoding='utf8'))['target_distance'])
        except (KeyError,ValueError,TypeError, OSError):pass
    rec={'status':overall,'pipeline_status':status,'reason':reason,
         'target_distance':goal,'certified_lower_bound':goal if overall==SUCCESS else None,
         'round':roundno,'source_input':str(source.resolve()),'normalized_input_sha256':inputhash,
         'scope':f'J=3 L=12 target d>={goal}; specified half-period family only',
         'positive_certificate':overall==SUCCESS,
         'result_file':'result.json','pipeline_file':'DABC_pipeline_status.json',
         'C_report':'C_independent_audit.json' if overall==SUCCESS else None,
         'updated_at_local':time.strftime('%Y-%m-%d %H:%M:%S')}
    if extra:rec.update(extra)
    write_json(out/'GENERAL_STATUS.json',rec)
    return rec

def run_subprocess(cmd,logpath):
    # stdout/stderr streamed to console and an independent persistent log.
    with logpath.open('a',encoding='utf8') as log:
        log.write('\n=== START '+time.strftime('%Y-%m-%d %H:%M:%S')+' ===\n')
        log.flush()
        # -u on Python interpreter makes progress visible during long root tasks.
        proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                              text=True,encoding='utf-8',errors='replace',bufsize=1)
        assert proc.stdout is not None
        for line in proc.stdout:
            print(line,end='',flush=True)
            log.write(line);log.flush()
        code=proc.wait()
        log.write('=== EXIT '+str(code)+' ===\n');log.flush()
    return code

class _Tee:
    def __init__(self,stream,log):self.stream=stream;self.log=log
    def write(self,s):
        n=self.stream.write(s);self.log.write(s);self.log.flush();return n
    def flush(self):self.stream.flush();self.log.flush()
    def __getattr__(self,k):return getattr(self.stream,k)


def run_live_round(cmd,logpath,cache):
    # Okada uses captured native subprocesses and thread pools; no persistent
    # Python child or untrusted on-disk cache is needed for its rounds.
    import run_DABC_e2e as E
    with logpath.open('a',encoding='utf8') as log:
        log.write('\n=== LIVE ROUND START '+time.strftime('%Y-%m-%d %H:%M:%S')+' ===\n')
        with contextlib.redirect_stdout(_Tee(sys.stdout,log)),contextlib.redirect_stderr(_Tee(sys.stderr,log)):
            E.main(cmd[3:],_round_cache=cache)
        log.write('=== LIVE ROUND EXIT 0 ===\n')
    return 0


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',required=True,type=pathlib.Path,help='One seed JSON, bare or full schema')
    p.add_argument('--out',required=True,type=pathlib.Path,help='Unique directory for this seed; reusable for resume')
    p.add_argument('--partial-doubled-certificate',type=pathlib.Path,
                   help='Verify an explicit, negative-only full_half certificate before catalog expansion')
    p.add_argument('--no-early-doubled',action='store_true')
    p.add_argument('--P',type=int,default=None,help='Default 192 if omitted from input')
    p.add_argument('--target-distance','--d',type=int,choices=(10,12,14,16,18,20),default=None,
                   help='Requested lower bound; 10/12/14 only. CLI overrides JSON. Default 14.')
    p.add_argument('--J',type=int,default=None,help='Currently only 3')
    p.add_argument('--L',type=int,default=None,help='Currently only 12')
    p.add_argument('--family',choices=FAMILY,default=None,
                   help='Default full_half if 4|P; translation_half if P=2 mod 4; obey explicit input family')
    p.add_argument('--workers',type=int,default=4)
    p.add_argument('--root-batch',type=int,default=24,help='Canonical roots per round (0=all)')
    p.add_argument('--node-limit',type=int,default=3000000,help='Incremental nodes per root per round; 0=unlimited')
    p.add_argument('--seconds-limit',type=float,default=120.,help='Root time budget in each round; 0=unlimited')
    p.add_argument('--max-rounds',type=int,default=0,help='0=run until conclusive or resource limitation; N=resume-safe checkpoint after N rounds')
    p.add_argument('--max-r-combinations',type=int,default=20000000)
    p.add_argument('--max-composed-words',type=int,default=None,help='Cap all base kernel words for W>=14; hit means INCOMPLETE')
    p.add_argument('--max-kernel-dim',type=int,default=12,
                   help='For affine quotient; increase if hit (runtime exponential in dimension)')
    p.add_argument('--progress-every',type=int,default=12)
    p.add_argument('--a-engine',choices=('legacy','okada'),default='legacy',help='Stage-A backend only; Okada requires g++ and P<=384')
    p.add_argument('--no-symmetry',action='store_true',help='Fallback exact all-root DFS; slower')
    p.add_argument('--deep-D',action='store_true',help='Use optional slower filter (P=192 only)')
    p.add_argument('--no-round-screen-cache',action='store_true',help='Use separate round subprocesses; recompute D and algebraic screens each round')
    args=p.parse_args(argv)
    if args.a_engine=='okada' and args.no_symmetry:
        p.error('Okada A requires --symmetry-a; do not specify --no-symmetry')
    if any(x<0 for x in (args.root_batch,args.node_limit,args.seconds_limit,args.max_rounds,args.max_kernel_dim)) or args.workers<1:
        p.error('Invalid resource parameter')
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    inputpath=out/'input_normalized.json'
    try:
        normalized=load_and_normalize(args.input,args)
    except ValueError as exc:
        # An A30 violation not repairable with +P/2 within this family is a
        # NEGATIVE RESULT ABOUT THIS FAMILY ONLY, not a global seed NO_GO.
        msg=str(exc)
        overall=('NO_VALID_A30_IN_SPECIFIED_FAMILY' if 'A30 cannot be restored by half-period toggles' in msg
                 else 'INVALID_INPUT')
        r=state(out,args.input,'',0,overall,overall,msg)
        print('GENERAL='+json.dumps(r,ensure_ascii=False))
        return 0 if overall.startswith('NO_VALID_') else 2
    except Exception as exc:
        r=state(out,args.input,'',0,'INVALID_INPUT','INVALID_INPUT',f'{type(exc).__name__}: {exc}')
        print('GENERAL='+json.dumps(r,ensure_ascii=False));return 2
    if normalized['P']>384:
        p.error('P>384 is not supported by this extended release')
    if args.a_engine=='okada' and (3*(normalized['P']//2)>576):
        r=state(out,args.input,'',0,'UNSUPPORTED_OKADA_A_NO_CERTIFICATE','UNSUPPORTED_A',
                'Okada independent checker supports <=576 base rows (P<=384).')
        print('GENERAL='+json.dumps(r,ensure_ascii=False));return 2
    engine_marker=out/'STAGE_A_ENGINE.txt'
    if engine_marker.exists():
        if engine_marker.read_text(encoding='utf8').strip()!=args.a_engine:
            raise ValueError('STOP: output checkpoint belongs to another Stage-A engine; choose a NEW --out')
    else:
        old_root_dir=out/'base_kernel'/'rooted'
        old_proof_dir=out/'base_kernel'/'okada_proofs'
        if (old_root_dir.exists() and any(old_root_dir.rglob('r*.json'))) or old_proof_dir.exists():
            raise ValueError('STOP: pre-existing Stage-A artifacts without engine marker; choose a NEW --out')
        engine_marker.write_text(args.a_engine+'\n',encoding='utf8')
    sig=digest(normalized)
    if inputpath.exists():
        if digest(json.loads(inputpath.read_text(encoding='utf8')))!=sig:
            raise ValueError('STOP: --out contains checkpoints of a DIFFERENT seed or family')
    else:write_json(inputpath,normalized)
    print('INPUT_SHA256='+sig,flush=True)
    print(f'SCOPE=J3 L12 d>={normalized["target_distance"]}; only supplied +P/2 change family',flush=True)
    print('FAMILY='+normalized['modification_family']+' P='+str(normalized['P']),flush=True)
    codefile=pathlib.Path(__file__).with_name('run_DABC_e2e.py')
    rounds=0
    # Only live Okada sessions reuse screens; restart always recomputes.
    round_cache={} if args.a_engine=='okada' and not args.deep_D and not args.no_round_screen_cache else None
    previous_counts=None
    while True:
        rounds+=1
        print(f'GENERAL_ROUND={rounds} START',flush=True)
        cmd=[sys.executable,'-u',str(codefile),
             '--input',str(inputpath),'--out',str(out),
             '--root-count',str(args.root_batch),
             '--node-limit',str(args.node_limit),'--seconds-limit',str(args.seconds_limit),
             '--workers',str(args.workers),'--progress-every',str(args.progress_every),
             '--max-candidate-attempts','0',
             '--max-kernel-dim',str(args.max_kernel_dim)]
        if args.max_composed_words is not None:cmd.extend(['--max-composed-words',str(args.max_composed_words)])
        cmd.extend(['--max-r-combinations',str(args.max_r_combinations)])
        if not args.no_symmetry:cmd.extend(['--symmetry-a','--structural-a'])
        cmd.extend(['--a-engine',args.a_engine])
        if args.partial_doubled_certificate is not None:
            cmd.extend(['--partial-doubled-certificate',str(args.partial_doubled_certificate.resolve())])
        if args.no_early_doubled:
            cmd.append('--no-early-doubled')
        if args.deep_D:cmd.append('--deep-screen')
        try:ret=(run_live_round(cmd,out/'run_general.log',round_cache) if round_cache is not None
                 else run_subprocess(cmd,out/'run_general.log'))
        except KeyboardInterrupt:
            r=state(out,args.input,sig,rounds,'INTERRUPTED_SAFE_TO_RESUME','INTERRUPTED',
                    'Same --input and --out can resume; in-progress root may need retry')
            print('\nGENERAL='+json.dumps(r,ensure_ascii=False));return 130
        except Exception as exc:
            r=state(out,args.input,sig,rounds,'ENGINE_ERROR_NO_CERTIFICATE','ENGINE_ERROR',str(exc))
            print('GENERAL='+json.dumps(r,ensure_ascii=False));return 1
        pipelinefile=out/'DABC_pipeline_status.json'
        if ret!=0 or not pipelinefile.exists():
            r=state(out,args.input,sig,rounds,'ENGINE_ERROR_NO_CERTIFICATE','FAILED_TO_RUN',
                    f'Pipeline return code={ret}; inspect run_general.log; no distance certificate')
            print('GENERAL='+json.dumps(r,ensure_ascii=False));return 1
        report=json.loads(pipelinefile.read_text(encoding='utf8'))
        stage=report.get('stage');status=report.get('status');reason=report.get('reason')
        if status==SUCCESS:
            # The wrapper is a second fail-closed gate: never trust a success
            # label in pipeline_status.json alone.  Re-run the independent C
            # audit from the exact normalized seed, fresh source matrices,
            # certified roots, affine conditions and physical CSS/girth/ranks.
            try:
                if args.a_engine=='okada':
                    from apm_okada_A_adapter import verify_proof_package
                    _,_,_,_,cfg=A.make_spec(normalized)
                    gate=verify_proof_package(cfg,out/'base_kernel',workers=args.workers,
                                              w=max(12,normalized['target_distance']-2))
                    if gate['status']!='PASS_COMPLETE_PROOF_TREES':
                        raise ValueError('Incomplete Okada proof package at final gate')
                from verify_C_independent import verify
                checked=verify(inputpath,out)
                if checked.get('result')!='PASS_CONDITIONAL_C_CERTIFICATE_AUDIT':
                    raise ValueError('Independent C did not return conditional PASS')
                if not args.no_symmetry:
                    a=json.loads((out/'A_orbit_independent_audit.json').read_text(encoding='utf8'))
                    if not a.get('full_A_target_weight_complete'):
                        raise ValueError('Independent symmetry A audit incomplete')
            except Exception as exc:
                r=state(out,args.input,sig,rounds,'C_RECHECK_FAILED_NO_CERTIFICATE',status,
                        f'{type(exc).__name__}: {exc}',{'stage':'C'})
                print('GENERAL='+json.dumps(r,ensure_ascii=False));return 1
            r=state(out,args.input,sig,rounds,SUCCESS,status,
                    'Independent conditional certificate rechecked',
                    {'C_report':'C_independent_audit.json',
                     'root_counts':{'X':normalized['L']*normalized['P']//2,
                                    'Z':normalized['L']*normalized['P']//2}})
            print('GENERAL='+json.dumps(r,ensure_ascii=False));return 0
        if status==NEGATIVE:
            negative=json.loads((out/'result.json').read_text(encoding='utf8'))
            if negative.get('status')!=NEGATIVE:
                r=state(out,args.input,sig,rounds,'NEGATIVE_REPORT_INCONSISTENT',status,
                        'result.json does not contain certified NO_GO; no conclusion',{'stage':stage})
                print('GENERAL='+json.dumps(r,ensure_ascii=False));return 1
            r=state(out,args.input,sig,rounds,'PROVEN_NO_SOLUTION_IN_SPECIFIED_FAMILY',status,reason,
                    {'stage':stage})
            print('GENERAL='+json.dumps(r,ensure_ascii=False));return 0
        if status=='PENDING_OR_UNDECIDED' and stage=='A' and reason=='BASE_KERNEL_CATALOG_INCOMPLETE':
            counts=report.get('root_counts',{})
            r=state(out,args.input,sig,rounds,'A_IN_PROGRESS',status,reason,
                    {'root_counts':counts,'stage':'A'})
            progress={'round':rounds,'root_counts':counts}
            if report.get('partial_export_deferred') is True:
                progress.update(root_counts_kind=report['root_counts_kind'],
                                orbit_coverage_counts=report['orbit_coverage_counts'],
                                canonical_roots_expected_per_side=report['canonical_roots_expected_per_side'])
                r.update({k:v for k,v in progress.items() if k not in ('round','root_counts')})
                write_json(out/'GENERAL_STATUS.json',r)
            print('PROGRESS='+json.dumps(progress,ensure_ascii=False),flush=True)
            work=None
            if args.a_engine=='okada':
                # Scheduling telemetry only. This report cannot certify a root or distance.
                try:
                    catalog_report=json.loads((out/'base_kernel'/'APM_KERNEL_CATALOG_REPORT.json').read_text(encoding='utf8'))
                    work=catalog_report['okada_stage_A']['round_work']
                    if not all(type(work[k]) is int and work[k]>=0 for k in ('tasks','new_nodes','new_verified_roots')):
                        raise ValueError('invalid round telemetry')
                except (OSError,ValueError,KeyError,TypeError):
                    work=None
                if work is not None:
                    print('GENERAL_A_WORK='+json.dumps({'round':rounds,**work}),flush=True)
            advanced=work is not None and (work['new_nodes']>0 or work['new_verified_roots']>0)
            if args.a_engine=='okada' and previous_counts==counts and args.root_batch and not advanced:
                r=state(out,args.input,sig,rounds,'PARTIAL_SAFE_TO_RESUME',status,
                        'No new completed roots and no reported root work; inspect limits and checkpoint logs',
                        {'root_counts':counts,'stage':'A'})
                print('GENERAL='+json.dumps(r,ensure_ascii=False));return 0
            previous_counts=counts
            if args.max_rounds and rounds>=args.max_rounds:
                r=state(out,args.input,sig,rounds,'PARTIAL_SAFE_TO_RESUME',status,reason,
                        {'root_counts':counts,'stage':'A'})
                print('GENERAL='+json.dumps(r,ensure_ascii=False));return 0
            continue
        # Unfinished resource-limited A/B, unverified C, unsupported input,
        # or orbit disagreement are all fail-closed, NEVER successful.
        r=state(out,args.input,sig,rounds,'UNDECIDED_OR_FAILED_NO_CERTIFICATE',status,reason,
                {'stage':stage,'full_pipeline_status':report})
        print('GENERAL='+json.dumps(r,ensure_ascii=False));return 1

if __name__=='__main__':
    sys.exit(main())
