#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""J=3,L=12: choose P and target d, generate fresh ABC-valid APM seed, then D->A->B->C.

Verified W12 path: 12<=P<=384 divisible by four, d=10/12/14. Experimental W14/W16/W18 path: d=16/18/20, no full-P high-target production success benchmark.
Each seed is independent, and only the +P/2 full_half modification family is searched.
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

SUCCESS='CONSTRUCTED_AND_C_AUDITED'
TERMINAL_NEG={'PROVEN_NO_SOLUTION_IN_SPECIFIED_FAMILY','NO_VALID_A30_IN_SPECIFIED_FAMILY'}


def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()


def save_json(path,obj):
    path=pathlib.Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    os.replace(tmp,path)


def read_json(path):
    return json.loads(pathlib.Path(path).read_text(encoding='utf-8-sig'))


def rng_from_state(data):
    rng=random.Random(data['rng_seed'])
    if data.get('rng_state'):
        st=data['rng_state']
        rng.setstate((int(st[0]),tuple(st[1]),st[2]))
    return rng


def arm_weights(P,strategy):
    """P-sensitive *sampling bias*, not a mathematical restriction or a distance theorem.

    For P=140 and P=136, preserve the previous successful strategies exactly.
    For remaining admissible P use divisor-based multiplier pools plus a full-unit pool.
    """
    if strategy=='uniform': return [('uniform_units',1)]
    if strategy=='half': return [('one_mod'+str(P//2),1)]
    if strategy=='quarter': return [('one_mod'+str(P//4),1)]
    if P==140:
        if strategy=='balanced':
            return [('one_mod7',5),('one_mod14',4),('one_mod28',3),('one_mod35',3),
                    ('one_mod5',1),('one_mod10',1),('uniform_units',1)]
        return [('one_mod7',3),('one_mod14',2),('one_mod28',1),('one_mod35',2),
                ('uniform_units',4)]
    if P==136:
        if strategy=='balanced':
            return [('one_mod68',8),('one_mod34',3),('one_mod17',2),
                    ('one_mod4',1),('uniform_units',1)]
        return [('one_mod68',4),('one_mod34',3),('one_mod4',2),('uniform_units',3)]
    # Weights are heuristic; every sampled candidate still passes the same exact conditions.
    divisors=[(P//2,8),(P//4,4)]
    # Odd prime-power factors and prime factors add variety for P=120,124,128,132,192,...
    for prime,exp,power in K.factor_prime_powers(P):
        if power>2:divisors.append((power,3))
        if prime>2:divisors.append((prime,2))
    if P%8==0:divisors.append((P//8,2))
    divisors.append((4,1))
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
    weights=arm_weights(P,args.strategy)
    for trial_inc in range(1,args.generation_budget+1):
        state['generator_trials']+=1
        arm=rng.choices([a for a,_ in weights],weights=[w for _,w in weights],k=1)[0]
        a,c=multipliers(rng,P,arm)
        sampler=K.KernelSampler(K.active_matrix(a,c,P),P)
        for _ in range(args.draws_per_slope):
            y=sampler.sample(rng)
            g={'a':a,'b':y[:6],'c':c,'d':y[6:]}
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
                 'modification_family':'full_half','seed':g,
                 'generator':{'method':'KernelSampler_A30_P_sensitive_random_pools',
                     'arm':arm,'slope_trial':state['generator_trials'],
                     'draws_per_slope':args.draws_per_slope,
                     'rng_seed':args.rng_seed,'strategy':args.strategy,'sha256_seed':h},
                 'physical_precheck':physical,
                 'checks':{'A30':True,'B_noncommutative':True,'Psi3_nonzero':True,
                           'C4_free_XZ':True,'not_a_distance_certificate':True}}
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
                           text=True,encoding='utf-8',errors='replace',bufsize=1)
        assert p.stdout is not None
        for line in p.stdout:
            fp.write(line);fp.flush()
            print(line,end='',flush=True)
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
    os.replace(tmp,target)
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
    dirs=[[tag] for tag in A.TAGS]
    expected=A.changed(res['seed'],args.P,dirs,int(res['direction_mask']))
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
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument('--P',type=int,required=True,help='Even lifting size divisible by 4')
    p.add_argument('--d','--target-distance',type=int,required=True,choices=(10,12,14,16,18,20),
                   help='Requested conditional certified distance lower bound; W14/W16/W18 remain experimental and may hit resource limits.')
    p.add_argument('--out',type=pathlib.Path,default=None,
                   help='Unique checkpoint folder; defaults to runs/P{P}_D{d} beside this script')
    p.add_argument('--coefficients-dir',type=pathlib.Path,default=None,
                   help='Directory for C-certified coefficients; default: sibling codes/ (main_algs/codes)')
    p.add_argument('--rng-seed',type=int,default=20261107)
    p.add_argument('--strategy',choices=('balanced','diverse','half','quarter','uniform'),default='balanced')
    p.add_argument('--max-seeds',type=int,default=0,
                   help='Max generated seeds; 0 = keep trying until FIRST C-certified code (no seed-count limit)')
    p.add_argument('--generation-budget',type=int,default=30000,
                   help='Max multiplier-array draws per new seed per invocation')
    p.add_argument('--draws-per-slope',type=int,default=32)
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
    args=p.parse_args(argv)
    if args.a_engine=='okada' and 3*(args.P//2)>576:
        p.error('Okada A proof verifier supports P<=384; run with --a-engine legacy for larger P')
    if args.P<12 or args.P>384 or args.P%4:
        p.error('Supported P: 12..384 inclusive, divisible by 4')
    if args.coefficients_dir is None:
        args.coefficients_dir = default_coefficients_dir()
    args.coefficients_dir = args.coefficients_dir.expanduser().resolve()
    print('COEFFICIENTS_DESTINATION', args.coefficients_dir,
          '(export only after C-certified construction)', flush=True)
    if args.max_seeds<0 or args.generation_budget<1 or args.draws_per_slope<1 or args.workers<1 or any(
        x<0 for x in (args.progress,args.root_batch,args.node_limit,args.seconds_limit,args.max_rounds,args.max_kernel_dim)):
        p.error('Invalid resource setting')
    out=(args.out if args.out else pathlib.Path(__file__).resolve().parent/'runs'/f'P{args.P}_D{args.d}').resolve()
    out.mkdir(parents=True,exist_ok=True)
    sf=out/state_filename(args.P,args.d)
    if sf.exists():
        state=read_json(sf)
        expected=(args.P,args.d,args.rng_seed,args.strategy,args.draws_per_slope,'full_half')
        actual=(state['P'],state['d'],state['rng_seed'],state['strategy'],state['draws_per_slope'],state['family'])
        if actual!=expected:raise ValueError('STOP: Current input differs from existing checkpoint. Use a new --out.')
        if state.get('a_engine','legacy')!=args.a_engine:
            raise ValueError('STOP: Cannot mix old and new Stage-A engines in the same generator output. Use a new --out.')
    else:
        # Do not silently append to pre-existing different P or target domains.
        if any(out.iterdir()):
            raise ValueError('STOP: --out is not empty and has no matching generator state')
        state={'P':args.P,'d':args.d,'J':3,'L':12,'family':'full_half',
               'rng_seed':args.rng_seed,'strategy':args.strategy,
               'draws_per_slope':args.draws_per_slope,'a_engine':args.a_engine,'generator_trials':0,
               'generated':[],'rng_state':None,'last_generation_stats':{}}
        save_json(sf,state)
    # In single-code mode the generator stops on the FIRST positive C certificate.
    # max_seeds=0 means unlimited seed attempts; negative or partial results are NOT successes.
    seq=1
    while args.max_seeds==0 or seq<=args.max_seeds:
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
            seq+=1
            continue
        print('RUN_DABC',seq,'/',('UNLIMITED_UNTIL_FIRST_SUCCESS' if args.max_seeds==0 else args.max_seeds),entry['id'],f'P={args.P} d>={args.d}',flush=True)
        cmd=[sys.executable,'-u',str(pathlib.Path(__file__).with_name('run_general_seed.py')),
             '--input',str(inputpath),'--P',str(args.P),'--d',str(args.d),
             '--family','full_half','--out',str(runout),
             '--workers',str(args.workers),'--root-batch',str(args.root_batch),
             '--node-limit',str(args.node_limit),'--seconds-limit',str(args.seconds_limit),
             '--max-rounds',str(args.max_rounds),'--max-kernel-dim',str(args.max_kernel_dim),
             '--a-engine',args.a_engine]
        if args.max_composed_words is not None:cmd.extend(['--max-composed-words',str(args.max_composed_words)])
        cmd.extend(['--max-r-combinations',str(args.max_r_combinations)])
        if args.no_symmetry:cmd.append('--no-symmetry')
        try:ret=append_log_and_run(cmd,runout/'seed_to_dabc.log')
        except KeyboardInterrupt:
            export_summary(out,state,args.P,args.d)
            print('INTERRUPTED_SAFE_TO_RESUME: rerun same command',flush=True)
            return 130
        current=read_json(stfile).get('status') if stfile.exists() else 'MISSING_STATUS'
        export_summary(out,state,args.P,args.d)
        print('SEED_RESULT',entry['id'],'status',current,'exit_code',ret,flush=True)
        if ret==0 and current==SUCCESS:
            export_coefficients(out,entry,args)
            print('FINAL ONE_CODE_SUCCESS',entry['id'],'P',args.P,'d>=',args.d,flush=True)
            return 0
        if ret==0 and current in TERMINAL_NEG:
            seq+=1
            continue
        print('FINAL INCONCLUSIVE_OR_PARTIAL',entry['id'],current,
              '; must resume same seed; NOT a distance/no-solution result',flush=True)
        return 4
    export_summary(out,state,args.P,args.d)
    print('FINAL SEED_BUDGET_EXHAUSTED; not a no-solution proof for this P',flush=True)
    return 2

if __name__=='__main__':sys.exit(main())
