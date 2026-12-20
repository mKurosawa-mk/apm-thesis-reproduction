#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""J=3,L=12: choose P and target d, generate fresh ABC-valid APM seed, then D->A->B->C.

Verified W12 path: 12<=P<=384 even (P=2 mod 4 experimental), d=10/12/14. Experimental W14/W16/W18 path: d=16/18/20, no full-P high-target production success benchmark.
Each seed is independent, and only the +P/2 family (full_half if 4|P, otherwise translation_half) is searched.
max-seeds counts D-nonexcluded seeds by default (not certified D rejections).
max-seeds=0 keeps generating independently until the FIRST C-certified code is found.
Only that one successful code is exported into the coefficients destination.
An INCOMPLETE run NEVER becomes a success or a no-solution statement.
The DABC distance bound is conditional on the rooted/affine proof engine completeness.
"""
from __future__ import annotations
import argparse,csv,hashlib,json,math,os,pathlib,random,subprocess,sys,time
from collections import Counter
import kasai_sequential_search as K
import apm_construct as A
import apm_sequential_generator as Q

SUCCESS='CONSTRUCTED_AND_C_AUDITED'
TERMINAL_NEG={'PROVEN_NO_SOLUTION_IN_SPECIFIED_FAMILY','NO_VALID_A30_IN_SPECIFIED_FAMILY'}


def negative_budget_cost(info,mode):
    # Only certified D rejection is free. Unknown stages are not silently skipped.
    if mode=='generated':return 1
    if info.get('status')!='PROVEN_NO_SOLUTION_IN_SPECIFIED_FAMILY':
        raise ValueError('Unexpected pre-D/invalid generated seed; inspect checkpoint')
    stage=info.get('stage')
    if stage in ('D','D_DEEP'):return 0
    if stage in ('A','B','C') or (isinstance(stage,str) and stage.startswith('A_')):return 1
    raise ValueError(f'Unrecognized negative stage {stage!r}; inspect checkpoint')


def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()


def _replace_with_windows_retry(tmp, target):
    # Keep the same fully written temporary file and retry only Windows locks.
    deadline = time.monotonic() + 30.0
    warned = False
    while True:
        try:
            os.replace(tmp, target)
            return
        except PermissionError as exc:
            if getattr(exc, 'winerror', None) not in (5, 32, 33):
                raise
            if time.monotonic() >= deadline:
                raise
            if not warned:
                print('SAVE_RETRY Windows file lock:', str(target), flush=True)
                warned = True
            time.sleep(0.25)


def save_json(path,obj):
    path=pathlib.Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    _replace_with_windows_retry(tmp,path)


def read_json(path):
    return json.loads(pathlib.Path(path).read_text(encoding='utf-8-sig'))


def rng_from_state(data):
    rng=random.Random(data['rng_seed'])
    if data.get('rng_state'):
        st=data['rng_state']
        rng.setstate((int(st[0]),tuple(st[1]),st[2]))
    return rng


def family_for(P):
    return 'translation_half' if P%4 else 'full_half'


LEGACY_BALANCED_WEIGHTS = {
    136: [('one_mod68', 8), ('one_mod34', 3), ('one_mod17', 2),
          ('one_mod4', 1), ('uniform_units', 1)],
    140: [('one_mod7', 5), ('one_mod14', 4), ('one_mod28', 3), ('one_mod35', 3),
          ('one_mod5', 1), ('one_mod10', 1), ('uniform_units', 1)],
}


def arm_weights(P,strategy):
    """Return the ordered multiplier pools and their sampling weights."""
    if strategy=='uniform': return [('uniform_units',1)]
    if strategy=='half': return [('one_mod'+str(P//2),1)]
    if strategy=='quarter':
        if P%4:raise ValueError('quarter strategy requires P divisible by 4')
        return [('one_mod'+str(P//4),1)]
    if strategy=='balanced-legacy':
        return LEGACY_BALANCED_WEIGHTS[P]
    if strategy=='diverse' and P==140:
        return [('one_mod7',3),('one_mod14',2),('one_mod28',1),('one_mod35',2),
                ('uniform_units',4)]
    if strategy=='diverse' and P==136:
        return [('one_mod68',4),('one_mod34',3),('one_mod4',2),('uniform_units',3)]
    # Weights are heuristic; every sampled candidate still passes the same exact conditions.
    divisors=[(P//2,8)]+([(P//4,4)] if P%4==0 else [])
    # Include prime powers greater than 2 and odd prime factors.
    for prime,exp,power in K.factor_prime_powers(P):
        if power>2:divisors.append((power,3))
        if prime>2:divisors.append((prime,2))
    if P%8==0:divisors.append((P//8,2))
    if P%4==0:divisors.append((4,1))
    seen={};ordered=[]
    for v,w in divisors:
        if v<=1 or v in seen:continue
        seen[v]=True;ordered.append(('one_mod'+str(v),w))
    if strategy=='diverse':
        ordered=[(k,max(1,w//3)) for k,w in ordered]
        ordered.append(('uniform_units',6))
    else:ordered.append(('uniform_units',1))
    return ordered


def multipliers(rng,P,arm):
    U=K.units(P)
    if arm=='uniform_units':pool=U
    else:
        if not arm.startswith('one_mod'):raise ValueError('Unknown sampling arm '+arm)
        v=int(arm[len('one_mod'):]);pool=[x for x in U if x%v==1]
        if not pool:raise ValueError('Empty multiplier pool '+arm)
    return [rng.choice(pool) for _ in range(6)],[rng.choice(pool) for _ in range(6)]


def validate_fresh(g,P):
    if any(math.gcd(x,P)!=1 for key in ('a','c') for x in g[key]):
        raise AssertionError('NONUNIT_MULTIPLIER')
    if K.research_checks(g,P)!='ACCEPT':raise AssertionError('GENERATOR_ABC_FAIL')
    if not A.try_seed_valid(g,P)['ABC']:raise AssertionError('INDEPENDENT_APM_ABC_FAIL')
    cols={side:A.columns(g,P,side) for side in ('X','Z')}
    if not A.same_css(cols['X'],cols['Z'],P):raise AssertionError('PHYSICAL_CSS_FAIL')
    rows={side:A.rows_from_cols(cols[side],3*P) for side in ('X','Z')}
    import apm_d14_condition_solver as S
    rx=len(S.row_basis(rows['X']));rz=len(S.row_basis(rows['Z']))
    k=12*P-rx-rz
    if k<=0:raise AssertionError('NONPOSITIVE_K')
    if A.has_four_cycles(cols['X']) or A.has_four_cycles(cols['Z']):
        raise AssertionError('PHYSICAL_4CYCLE_FAIL')
    return {'n':12*P,'rank_HX':rx,'rank_HZ':rz,'k':k,
            'CSS':True,'A30_B_Psi3_C4':True,'distance_not_verified':True}


def state_filename(P,d):return f'P{P}_D{d}_GENERATOR_STATE.json'
def csv_filename(P,d):return f'P{P}_D{d}_RESULTS.csv'


def write_seed_file(out,entry):
    path=out/entry['seed_file'];doc=entry['seed_data']
    if path.exists():
        if digest(read_json(path)['seed'])!=entry['sha256']:
            raise RuntimeError('STOP: Existing seed file hash differs from checkpoint')
    else:save_json(path,doc)
    return path


def generate_next(state,out,args):
    P=args.P;d=args.d
    rng=rng_from_state(state)
    known={x['sha256'] for x in state['generated']}
    counts=Counter()
    sequential=args.strategy=="sequential"
    weights=[] if sequential else arm_weights(P,args.strategy)
    for trial_inc in range(1,args.generation_budget+1):
        state['generator_trials']+=1
        if sequential:
            arm='sequential_full_apm'
            g,stats=Q.sequential_attempt(rng,P,args.sequential_nodes,args.sequential_branches)
            counts.update(stats)
            candidates=[] if g is None else [g]
        else:
            arm=rng.choices([a for a,_ in weights],weights=[w for _,w in weights],k=1)[0]
            a,c=multipliers(rng,P,arm)
            sampler=K.KernelSampler(K.active_matrix(a,c,P),P)
            def draws():
                for _ in range(args.draws_per_slope):
                    y=sampler.sample(rng)
                    yield {'a':a,'b':y[:6],'c':c,'d':y[6:]}
            candidates=draws()
        for g in candidates:
            if not any(K.commutator(g,i,j,P) for i,j in K.LATENT):
                counts['B_FAIL']+=1;continue
            if not K.psi3_nonzero(g,P):
                counts['PSI3_ZERO']+=1;continue
            if K.short_cycles(g,P,upto=4):
                counts['C4_FAIL']+=1;continue
            h=digest(g)
            if h in known:
                counts['DUPLICATE']+=1;continue
            physical=validate_fresh(g,P)
            number=len(state['generated'])+1
            sid=f'P{P}_SEED_{number:04d}'
            doc={'id':sid,'P':P,'J':3,'L':12,'target_distance':d,
                 'modification_family':family_for(P),'seed':g,
                 'generator':{'method':('Sequential_full_APM_witness_MRV_v1' if sequential else 'KernelSampler_A30_P_sensitive_random_pools'),
                     'arm':arm,'slope_trial':state['generator_trials'],
                     'draws_per_slope':args.draws_per_slope,
                     'rng_seed':args.rng_seed,'strategy':args.strategy,'sha256_seed':h},
                 'physical_precheck':physical,
                 'checks':{'A30':True,'B_noncommutative':True,'Psi3_nonzero':True,
                           'C4_free_XZ':True,'not_a_distance_certificate':True}}
            if sequential:
                doc['generator'].update(sequential_nodes=args.sequential_nodes,sequential_branches=args.sequential_branches,attempt_stats=dict(stats))
            elif args.strategy in ('balanced', 'balanced-legacy'):
                doc['generator']['arm_weights'] = weights
            entry={'id':sid,'seed_file':f'generated/{sid}.json','sha256':h,
                   'arm':arm,'trial':state['generator_trials'],
                   'status':'GENERATED_ABC_VALID','result_dir':f'runs/{sid}',
                   'seed_data':doc}
            state['generated'].append(entry)
            state['rng_state']=rng.getstate()
            state['last_generation_stats']=dict(counts)
            save_json(out/state_filename(P,d),state)
            write_seed_file(out,entry)
            print('GENERATED',sid,'arm',arm,'trial',entry['trial'],'sha256',h,flush=True)
            return entry
        if args.progress and trial_inc%args.progress==0:
            state['rng_state']=rng.getstate()
            state['last_generation_stats']=dict(counts)
            save_json(out/state_filename(P,d),state)
            print('GENERATION_PROGRESS',f'+{trial_inc}', 'total',state['generator_trials'],
                  'rejections',dict(counts),flush=True)
    state['rng_state']=rng.getstate()
    state['last_generation_stats']=dict(counts)
    save_json(out/state_filename(P,d),state)
    return None


def append_log_and_run(cmd,logpath):
    logpath.parent.mkdir(parents=True,exist_ok=True)
    with logpath.open('a',encoding='utf-8') as fp:
        fp.write('\n=== START '+time.strftime('%Y-%m-%d %H:%M:%S')+' ===\n')
        fp.flush()
        p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                           text=True,encoding='utf-8',errors='backslashreplace',bufsize=1,
                           env={**os.environ,'PYTHONUTF8':'1','PYTHONIOENCODING':'utf-8:backslashreplace'})
        assert p.stdout is not None
        for line in p.stdout:
            fp.write(line);fp.flush()
            try:
                print(line,end='',flush=True)
            except UnicodeEncodeError:
                enc=getattr(sys.stdout,'encoding',None) or 'utf-8'
                print(line.encode(enc,errors='backslashreplace').decode(enc),end='',flush=True)
        code=p.wait()
        fp.write(f'=== EXIT {code} {time.strftime("%Y-%m-%d %H:%M:%S")} ===\n')
        fp.flush()
    return code


def export_summary(out,state,P,d):
    rows=[]
    for z in state['generated']:
        st=out/z['result_dir']/'GENERAL_STATUS.json'
        info=read_json(st) if st.exists() else {}
        rows.append({'seed_id':z['id'],'seed_sha256':z['sha256'],
                     'arm':z['arm'],'slope_trial':z['trial'],
                     'status':info.get('status',z.get('status')),
                     'stage':info.get('stage',''),'reason':info.get('reason',''),
                     'certified_lower_bound':info.get('certified_lower_bound',''),
                     'result_dir':str((out/z['result_dir']).resolve())})
    target=out/csv_filename(P,d)
    tmp=target.with_name(target.name+'.tmp')
    with tmp.open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=['seed_id','seed_sha256','arm','slope_trial',
                              'status','stage','reason','certified_lower_bound','result_dir'])
        w.writeheader();w.writerows(rows)
    _replace_with_windows_retry(tmp,target)
    return rows


def default_coefficients_dir():
    """Default final code library: the codes/ sibling of generate2/.

    Runs and checkpoint locations are independent from this output destination.
    """
    return pathlib.Path(__file__).resolve().parent.parent / 'codes'


def export_coefficients(out,entry,args):
    """Export user's minimal JSON format after a positive C certificate; never claim exact d."""
    rdir=out/entry['result_dir']
    st=read_json(rdir/'GENERAL_STATUS.json')
    if st.get('status')!=SUCCESS or st.get('certified_lower_bound')!=args.d:
        raise RuntimeError('STOP: No matching C-certified bound')
    c=read_json(rdir/'C_independent_audit.json')
    if c.get('result')!='PASS_CONDITIONAL_C_CERTIFICATE_AUDIT':
        raise RuntimeError('STOP: Independent conditional C report not PASS')
    res=read_json(rdir/'result.json')
    if res.get('status')!='CONSTRUCTED_BY_THEOREM' or res.get('P')!=args.P or res.get('target_distance')!=args.d:
        raise RuntimeError('STOP: Result mismatch')
    if digest(res['seed'])!=entry['sha256']:
        raise RuntimeError('STOP: Result seed differs from generated seed checksum')
    # Decode the mask in the same ordered family as construction and C.
    family=family_for(args.P)
    if res.get('modification_family')!=family or c.get('modification_family')!=family:
        raise RuntimeError('STOP: Modification family mismatch in result or C report')
    if c.get('target_distance')!=args.d or not res.get('input_sha256') or c.get('input_sha256')!=res['input_sha256']:
        raise RuntimeError('STOP: C report does not match result identity/target')
    dirs,_=A.choices_from_json({'P':args.P,'modification_family':family})
    mask=res.get('direction_mask')
    if type(mask) is not int or not 0<=mask<(1<<len(dirs)):
        raise RuntimeError('STOP: Direction mask outside declared family')
    if type(c.get('direction_mask')) is not int or c['direction_mask']!=mask:
        raise RuntimeError('STOP: C report direction mask mismatch')
    expected=A.changed(res['seed'],args.P,dirs,mask)
    if expected!=res['improved_coefficients']:
        raise RuntimeError('STOP: Improved coefficients do not match declared +P/2 mask')
    if not A.try_seed_valid(expected,args.P)['ABC']:
        raise RuntimeError('STOP: Improved coefficients do not satisfy ABC')
    g=res['improved_coefficients']
    if any(len(g[k])!=6 or any(not 0<=int(v)<args.P for v in g[k]) for k in 'abcd'):
        raise RuntimeError('STOP: Invalid improved coefficients')
    # Independent C report contains the physical matrix audit.
    m=c['physical_matrix']
    n=int(m['n']);k=int(m['k'])
    if n!=12*args.P or k!=n-int(m['rank_HX'])-int(m['rank_HZ']):
        raise RuntimeError('STOP: n/k in C report inconsistent')
    doc={'P':args.P,'J':3,'L':12,
         'a':g['a'],'b':g['b'],'c':g['c'],'d':g['d'],
         'original_claims':{'n':n,'k':k,
             'd':f'>={args.d} (input DABC conditional claim; NOT independently certified by this export)'}}
    folder=(args.coefficients_dir or default_coefficients_dir()).expanduser().resolve()
    folder.mkdir(parents=True,exist_ok=True)
    filename=f'P{args.P}_D{args.d}_{entry["id"]}_{digest(g)[:12]}.json'
    path=folder/filename
    if path.exists():
        if read_json(path)!=doc:raise RuntimeError('STOP: Coefficient output filename collision with different content')
    else:save_json(path,doc)
    print('COEFFICIENTS_EXPORTED',path,flush=True)
    return path


def main(argv=None):
    # Logs must not abort the mathematical computation on a CP932 console.
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'):
            stream.reconfigure(errors='backslashreplace')
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument('--P',type=int,required=True,help='Even lifting size (P=2 mod 4 uses translation_half)')
    p.add_argument('--d','--target-distance',type=int,required=True,choices=(10,12,14,16,18,20),
                   help='Requested conditional certified distance lower bound; W14/W16/W18 remain experimental and may hit resource limits.')
    p.add_argument('--out',type=pathlib.Path,default=None,
                   help='Unique checkpoint folder; defaults to runs/P{P}_D{d} beside this script')
    p.add_argument('--coefficients-dir',type=pathlib.Path,default=None,
                   help='Directory for C-certified coefficients; default: sibling codes/ (main_algs/codes)')
    p.add_argument('--rng-seed',type=int,default=20261107)
    p.add_argument('--strategy',choices=('sequential','balanced','balanced-legacy','diverse','half','quarter','uniform'),
                   default='sequential',help='balanced-legacy replays the historical P=136 or P=140 sampler')
    p.add_argument('--max-seeds',type=int,default=20,
                   help='Budget in seed-budget-mode; 0 = unlimited until first success; generate-only counts generated seeds')
    p.add_argument('--seed-budget-mode',choices=('after-d','generated'),default='after-d',
                   help='after-d excludes certified D rejections; generated restores old counting')
    p.add_argument('--max-total-seeds',type=int,default=0,
                   help='Optional cap on ABC-valid seeds examined, including D rejections; 0 = no cap')
    p.add_argument('--generation-budget',type=int,default=30000,
                   help='Max multiplier-array draws (legacy) or sequential restarts per new seed per invocation')
    p.add_argument('--draws-per-slope',type=int,default=32)
    p.add_argument('--sequential-nodes',type=int,default=1200)
    p.add_argument('--sequential-branches',type=int,default=20)
    p.add_argument('--generate-only',action='store_true',help='Generate max-seeds initial codes only; no DABC or code export')
    p.add_argument('--progress',type=int,default=1000)
    p.add_argument('--workers',type=int,default=12)
    p.add_argument('--root-batch',type=int,default=12)
    p.add_argument('--node-limit',type=int,default=3000000)
    p.add_argument('--seconds-limit',type=float,default=120.)
    p.add_argument('--max-rounds',type=int,default=0,
                   help='DABC rounds per invocation (0=until decided or resource limitation)')
    p.add_argument('--max-kernel-dim',type=int,default=12)
    p.add_argument('--max-composed-words',type=int,default=None)
    p.add_argument('--max-r-combinations',type=int,default=20000000)
    p.add_argument('--a-engine',choices=('legacy','okada'),default='legacy')
    p.add_argument('--no-symmetry',action='store_true')
    p.add_argument('--no-early-doubled',action='store_true')
    args=p.parse_args(argv)
    if args.a_engine=='okada' and 3*(args.P//2)>576:
        p.error('Okada A proof verifier supports P<=384; run with --a-engine legacy for larger P')
    if args.P<12 or args.P>384 or args.P%2:
        p.error('Supported P: 12..384 inclusive, even')
    if args.P%4 and args.strategy=='quarter':
        p.error('quarter strategy requires P divisible by 4')
    if args.strategy=='balanced-legacy' and args.P not in LEGACY_BALANCED_WEIGHTS:
        p.error('balanced-legacy requires P=136 or P=140')
    if args.coefficients_dir is None:
        args.coefficients_dir = default_coefficients_dir()
    args.coefficients_dir = args.coefficients_dir.expanduser().resolve()
    print('COEFFICIENTS_DESTINATION', args.coefficients_dir,
          '(export only after C-certified construction)', flush=True)
    if args.sequential_nodes<1 or args.sequential_branches<1 or (args.generate_only and args.max_seeds<1):
        p.error('Positive sequential limits and finite max-seeds for generate-only required')
    if args.max_seeds<0 or args.max_total_seeds<0 or args.generation_budget<1 or args.draws_per_slope<1 or args.workers<1 or any(
        x<0 for x in (args.progress,args.root_batch,args.node_limit,args.seconds_limit,args.max_rounds,args.max_kernel_dim)):
        p.error('Invalid resource setting')
    out=(args.out if args.out else pathlib.Path(__file__).resolve().parent/'runs'/f'P{args.P}_D{args.d}{"_SEQ" if args.strategy=="sequential" else ""}').resolve()
    out.mkdir(parents=True,exist_ok=True)
    sf=out/state_filename(args.P,args.d)
    if sf.exists():
        state=read_json(sf)
        expected=(args.P,args.d,args.rng_seed,args.strategy,args.draws_per_slope,family_for(args.P))
        saved_strategy = state['strategy']
        if (saved_strategy=='balanced' and state['P'] in LEGACY_BALANCED_WEIGHTS
                and 'arm_weights' not in state):
            saved_strategy = 'balanced-legacy'
            if args.strategy=='balanced':
                raise ValueError('STOP: Use --strategy balanced-legacy for this checkpoint, or a new --out for balanced.')
        actual=(state['P'],state['d'],state['rng_seed'],saved_strategy,state['draws_per_slope'],state['family'])
        if actual!=expected:raise ValueError('STOP: Current input differs from existing checkpoint. Use a new --out.')
        if ('arm_weights' in state and
                state['arm_weights'] != [list(arm) for arm in arm_weights(args.P,args.strategy)]):
            raise ValueError('STOP: Sampling weights differ from checkpoint. Use a new --out.')
        if args.strategy=='sequential' and state.get('sequential_config') != {'version':1,'nodes':args.sequential_nodes,'branches':args.sequential_branches}:
            raise ValueError('STOP: Sequential configuration differs from checkpoint')
        if state.get('a_engine','legacy')!=args.a_engine:
            raise ValueError('STOP: Cannot mix old and new Stage-A engines in the same generator output. Use a new --out.')
    else:
        # Do not silently append to pre-existing different P or target domains.
        if any(out.iterdir()):
            raise ValueError('STOP: --out is not empty and has no matching generator state')
        state={'P':args.P,'d':args.d,'J':3,'L':12,'family':family_for(args.P),
               'rng_seed':args.rng_seed,'strategy':args.strategy,
               'draws_per_slope':args.draws_per_slope,'a_engine':args.a_engine,'generator_trials':0,
               'generated':[],'rng_state':None,'last_generation_stats':{}}
        if args.strategy=='sequential':
            state['sequential_config']={'version':1,'nodes':args.sequential_nodes,'branches':args.sequential_branches}
        elif args.strategy in ('balanced', 'balanced-legacy'):
            state['arm_weights'] = arm_weights(args.P,args.strategy)
        save_json(sf,state)
    if args.generate_only:
        for entry in state['generated']:
            write_seed_file(out,entry)
        while len(state['generated'])<args.max_seeds:
            if generate_next(state,out,args) is None:
                export_summary(out,state,args.P,args.d)
                print('FINAL GENERATION_BUDGET_EXHAUSTED; not a no-solution proof',flush=True)
                return 3
        export_summary(out,state,args.P,args.d)
        print('FINAL INITIAL_SEEDS_ONLY',len(state['generated']),flush=True)
        return 0
    # Recount from the persisted terminal reports on every invocation. A partial
    # seed is resumed in place, and neither it nor D rejects can be double counted.
    seq=1
    used=0
    d_rejected=0
    def record_negative(info,entry):
        nonlocal used,d_rejected
        try:cost=negative_budget_cost(info,args.seed_budget_mode)
        except ValueError as exc:
            print('FINAL UNKNOWN_NEGATIVE_STAGE',entry['id'],str(exc),flush=True)
            return False
        used+=cost
        if info.get('stage') in ('D','D_DEEP'):d_rejected+=1
        print('SEED_BUDGET',f'used={used}/{args.max_seeds or "UNLIMITED"}',
              f'D_rejected={d_rejected}',f'total_examined={seq}',flush=True)
        return True
    while (args.max_seeds==0 or used<args.max_seeds) and (args.max_total_seeds==0 or seq<=args.max_total_seeds):
        if seq<=len(state['generated']):entry=state['generated'][seq-1]
        else:
            entry=generate_next(state,out,args)
            if entry is None:
                export_summary(out,state,args.P,args.d)
                print('FINAL GENERATION_BUDGET_EXHAUSTED; not a no-solution proof',flush=True)
                return 3
        inputpath=write_seed_file(out,entry)
        runout=out/entry['result_dir']
        stfile=runout/'GENERAL_STATUS.json'
        prev=read_json(stfile) if stfile.exists() else {}
        status=prev.get('status')
        if status==SUCCESS:
            export_coefficients(out,entry,args)
            export_summary(out,state,args.P,args.d)
            print('FINAL ONE_CODE_SUCCESS',entry['id'],'P',args.P,'d>=',args.d,flush=True)
            return 0
        if status in TERMINAL_NEG:
            print('SKIP_FINAL',entry['id'],status,flush=True)
            if not record_negative(prev,entry):
                export_summary(out,state,args.P,args.d)
                return 4
            seq+=1
            continue
        print('RUN_DABC',f'total_seed={seq}',f'budget_used={used}/{args.max_seeds or "UNLIMITED"}',entry['id'],f'P={args.P} d>={args.d}',flush=True)
        cmd=[sys.executable,'-u',str(pathlib.Path(__file__).with_name('run_general_seed.py')),
             '--input',str(inputpath),'--P',str(args.P),'--d',str(args.d),
             '--family',family_for(args.P),'--out',str(runout),
             '--workers',str(args.workers),'--root-batch',str(args.root_batch),
             '--node-limit',str(args.node_limit),'--seconds-limit',str(args.seconds_limit),
             '--max-rounds',str(args.max_rounds),'--max-kernel-dim',str(args.max_kernel_dim),
             '--a-engine',args.a_engine]
        if args.max_composed_words is not None:cmd.extend(['--max-composed-words',str(args.max_composed_words)])
        cmd.extend(['--max-r-combinations',str(args.max_r_combinations)])
        if args.no_symmetry:cmd.append('--no-symmetry')
        if args.no_early_doubled:cmd.append('--no-early-doubled')
        try:ret=append_log_and_run(cmd,runout/'seed_to_dabc.log')
        except KeyboardInterrupt:
            export_summary(out,state,args.P,args.d)
            print('INTERRUPTED_SAFE_TO_RESUME: rerun same command',flush=True)
            return 130
        current_info=read_json(stfile) if stfile.exists() else {}
        current=current_info.get('status','MISSING_STATUS')
        export_summary(out,state,args.P,args.d)
        print('SEED_RESULT',entry['id'],'status',current,'exit_code',ret,flush=True)
        if ret==0 and current==SUCCESS:
            export_coefficients(out,entry,args)
            print('FINAL ONE_CODE_SUCCESS',entry['id'],'P',args.P,'d>=',args.d,flush=True)
            return 0
        if ret==0 and current in TERMINAL_NEG:
            if not record_negative(current_info,entry):return 4
            seq+=1
            continue
        print('FINAL INCONCLUSIVE_OR_PARTIAL',entry['id'],current,
              '; must resume same seed; NOT a distance/no-solution result',flush=True)
        return 4
    export_summary(out,state,args.P,args.d)
    reason='SEED_BUDGET_EXHAUSTED' if args.max_seeds and used>=args.max_seeds else 'TOTAL_SEED_CAP_EXHAUSTED'
    print('FINAL',reason,f'budget_mode={args.seed_budget_mode}',f'used={used}',f'D_rejected={d_rejected}',f'total_examined={seq-1}', '; not a no-solution proof for this P',flush=True)
    return 2

if __name__=='__main__':sys.exit(main())
