#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Research-relaxed Kasai APM coefficient construction (A30, B_free, C4).

Based on Kasai, "Breaking the Orthogonality Barrier in Quantum LDPC Codes",
Quantum 10, 2205 (2026), arXiv:2601.08824v4, Sec.4 and 6.1--6.4.
The paper gives a *strategy*, not a reproducible exact code listing or UCB recipe.
Our sampling policies, UCB1 allocation, and Z/(p^k) nullspace implementation are
independent implementation choices. We never re-use prior search RESULTS.

Research-relaxed design requirements:
 A30: 30 active pair commutators vanish modulo P;
 B_free: at least one of six free pairs is noncommuting. Also independently
         verify physical Psi_3 is nonzero to rule out cancellations.
 C4: no four-cycles in HX and HZ; six-cycles are permitted.
 Previous strict experiments are NOT resumed in this condition profile.

For target P=192, the B+strict-C combination may be difficult/impossible.
Failure to find an instance within budget is UNKNOWN, not a no-go proof.

Usage: python kasai_sequential_search.py --P 192 --count 10 --max-attempts 100000 --out runs
Python 3.10+; standard library only.
"""
from __future__ import annotations
import argparse,csv,hashlib,json,math,random,time
from collections import Counter
from pathlib import Path

ACTIVE=[(i,j) for i in range(6) for j in range(6) if (i+j)%6!=3]
LATENT=[(i,(3-i)%6) for i in range(6)]


def factor_prime_powers(n):
    z=n;f=[];p=2
    while p*p<=z:
        if z%p==0:
            k=0;q=1
            while z%p==0:
                z//=p;k+=1;q*=p
            f.append((p,k,q))
        p+=1
    if z>1:f.append((z,1,z))
    return f

def valuation(x,p,k):
    if x==0:return k
    for v in range(k):
        if x%p:return v
        x//=p
    return k

class KernelSampler:
    """Uniformly sample modular solutions of Ax=0 by invertible row/column operations.

    Row and column diagonalization into p^valuation over Z/p^k. Column
    transformation V maps y -> x=Vy. Drawing each diagonal free/torsion
    variable uniformly gives unbiased kernel sample for fixed matrix.
    """
    def __init__(self,A,modulus):
        self.mod=modulus
        self.systems=[]
        for p,k,q in factor_prime_powers(modulus):
            self.systems.append(self._decompose(A,p,k,q))

    @staticmethod
    def _decompose(A,p,k,q):
        m=len(A);n=len(A[0]); M=[[v%q for v in row] for row in A]
        V=[[int(i==j) for j in range(n)] for i in range(n)]
        s=0; vals=[]
        while s<min(m,n):
            optimum=(k,None,None)
            for i in range(s,m):
                for j in range(s,n):
                    v=valuation(M[i][j],p,k)
                    if v<optimum[0]:optimum=(v,i,j)
            v,i,j=optimum
            if v==k:break
            if i!=s:M[i],M[s]=M[s],M[i]
            if j!=s:
                for row in M:row[s],row[j]=row[j],row[s]
                for row in V:row[s],row[j]=row[j],row[s]
            base=p**v
            u=(M[s][s]//base)%q
            scale=pow(u,-1,q)
            M[s]=[(scale*t)%q for t in M[s]]
            assert M[s][s]==base
            # Zero out column s by elementary row operations.
            for i2 in range(s+1,m):
                v2=(M[i2][s]//base)%q
                if v2:
                    for j2 in range(s,n):M[i2][j2]=(M[i2][j2]-v2*M[s][j2])%q
            # Zero out row s by elementary column operations.
            for j2 in range(s+1,n):
                v2=(M[s][j2]//base)%q
                if v2:
                    for i2 in range(s,m):M[i2][j2]=(M[i2][j2]-v2*M[i2][s])%q
                    for i2 in range(n):V[i2][j2]=(V[i2][j2]-v2*V[i2][s])%q
            vals.append(v);s+=1
        for i in range(m):
            for j in range(n):
                if i!=j and M[i][j]%q:raise AssertionError(('not diagonal',p,i,j,M[i][j]))
        return {'q':q,'p':p,'k':k,'vals':vals,'V':V,'n':n}

    def sample(self,rng):
        local=[]
        for S in self.systems:
            p,k,q=S['p'],S['k'],S['q'];y=[]
            for i in range(S['n']):
                if i>=len(S['vals']):y.append(rng.randrange(q))
                else:
                    v=S['vals'][i]
                    y.append((p**(k-v))*rng.randrange(p**v) if v else 0)
            x=[sum(vi*yi for vi,yi in zip(row,y))%q for row in S['V']]
            local.append((q,x))
        if len(local)==1:return local[0][1]
        out=[]
        for c in range(len(local[0][1])):
            out.append(sum(r*(self.mod//q)*pow(self.mod//q,-1,q) for q,v in local for r in [v[c]])%self.mod)
        return out


def active_matrix(a,c,P):
    A=[]
    for i,j in ACTIVE:
        row=[0]*12
        row[i]=-(c[j]-1)
        row[6+j]=a[i]-1
        A.append(row)
    return A


def commutator(g,i,j,P):
    return ((g['a'][i]-1)*g['d'][j]-(g['c'][j]-1)*g['b'][i])%P


def affine(g,side,r,blk,P):
    # APM map x -> check-index for each active row block, as in H_X/H_Z.
    if side=='HX':
        idx=(blk%6-r)%6
        return (g['a'][idx]%P,g['b'][idx]%P) if blk<6 else (g['c'][idx]%P,g['d'][idx]%P)
    idx=(r-blk%6)%6
    a,b=(g['c'][idx],g['d'][idx]) if blk<6 else (g['a'][idx],g['b'][idx])
    inv=pow(a,-1,P)
    return (inv,(-b*inv)%P)


def relative_affines(g,side,P):
    ab=[[affine(g,side,r,blk,P) for blk in range(12)] for r in range(3)]
    inv=[[pow(ab[r][blk][0],-1,P) for blk in range(12)] for r in range(3)]
    rel={}
    for r,s in ((0,1),(0,2),(1,2),(1,0),(2,1),(2,0)):
        rel[r,s]=[((ab[s][blk][0]*inv[r][blk])%P,
                   (ab[s][blk][1]-ab[s][blk][0]*inv[r][blk]*ab[r][blk][1])%P)
                  for blk in range(12)]
    return rel


def short_cycles(g,P,upto=6):
    # fixed-point criterion over Z/PZ. No matrix construction needed.
    # 4cycle: two distinct blocks induce same pair of check-index lines.
    # 6cycle: exactly three distinct row groups and three distinct blocks.
    for side in ('HX','HZ'):
        rel=relative_affines(g,side,P)
        for pair in ((0,1),(0,2),(1,2)):
            maps=rel[pair]
            for i in range(11):
                ai,bi=maps[i]
                for j in range(i+1,12):
                    aj,bj=maps[j]
                    if (bj-bi)%math.gcd((ai-aj)%P,P)==0:
                        return {'length':4,'side':side,'blocks':[i,j],'row_pair':pair}
        if upto<6:continue
        a01,a12,a20=rel[(0,1)],rel[(1,2)],rel[(2,0)]
        for i in range(12):
            a1,b1=a01[i]
            for j in range(12):
                if i==j:continue
                a2,b2=a12[j]
                am=a2*a1%P;bm=(a2*b1+b2)%P
                for k in range(12):
                    if k==i or k==j:continue
                    a3,b3=a20[k]
                    slope=a3*am%P;offset=(a3*bm+b3)%P
                    if offset%math.gcd((slope-1)%P,P)==0:
                        return {'length':6,'side':side,'blocks':[i,j,k]}
    return None


def psi3_nonzero(g,P):
    # Calculate Psi_3 = sum_{i+j=3} (F_i G_j + G_j F_i), GF(2).
    # One nonzero entry suffices. Compose affine permutations on fiber x.
    def compose(u,v,x):return (u[0]*(v[0]*x+v[1])+u[1])%P
    for x in range(P):
        counts=Counter()
        for i,j in LATENT:
            F=(g['a'][i],g['b'][i]);G=(g['c'][j],g['d'][j])
            counts[compose(F,G,x)]^=1
            counts[compose(G,F,x)]^=1
        if any(counts.values()):return True
    return False

UNITS_CACHE={}
def units(P):
    if P not in UNITS_CACHE:UNITS_CACHE[P]=[v for v in range(P) if math.gcd(v,P)==1]
    return UNITS_CACHE[P]

ARMS=['uniform_units','one_mod4','one_mod8','one_mod16','one_mod32','one_mod3','one_mod12','valuation_mixed']
def choose_multipliers(rng,P,arm):
    U=units(P)
    if arm=='uniform_units':pool=U
    elif arm=='one_mod3':pool=[x for x in U if x%3==1] if P%3==0 else U
    elif arm=='one_mod12':pool=[x for x in U if x%12==1] if P%12==0 else U
    elif arm=='valuation_mixed':
        # Independent value for each multiplier; no copied reference coefficients.
        buckets=[[x for x in U if x%t==1] for t in (4,8,16,32)]
        return [rng.choice(rng.choice(buckets)) for _ in range(6)],[rng.choice(rng.choice(buckets)) for _ in range(6)]
    else:
        mod=int(arm[7:])
        pool=[x for x in U if x%mod==1] or U
    return [rng.choice(pool) for _ in range(6)],[rng.choice(pool) for _ in range(6)]



# A second, explicitly APM-by-APM construction mode. Sample all F_i
# sequentially; for each G_j, solve its five commutation congruences
# exactly and backtrack if any partial short-cycle condition is violated.
def partial_affine(g,side,r,blk,P):
    if side=='HX':
        idx=(blk%6-r)%6
        if blk<6:return g['a'][idx]%P,g['b'][idx]%P
        c,d=g['c'][idx],g['d'][idx]
    else:
        idx=(r-blk%6)%6
        if blk<6:c,d=g['c'][idx],g['d'][idx]
        else:c,d=g['a'][idx],g['b'][idx]
        if c is None:return None
        inv=pow(c,-1,P)
        return inv,(-d*inv)%P
    if c is None:return None
    return c%P,d%P


def partial_short_cycles(g,P,upto=6):
    for side in ('HX','HZ'):
        per_row=[[partial_affine(g,side,r,blk,P) for blk in range(12)] for r in range(3)]
        maps={}
        for r,t in ((0,1),(0,2),(1,2),(1,0),(2,1),(2,0)):
            z=[]
            for blk in range(12):
                u,v=per_row[r][blk],per_row[t][blk]
                if u is None or v is None:z.append(None);continue
                inv=pow(u[0],-1,P)
                z.append((v[0]*inv%P,(v[1]-v[0]*inv*u[1])%P))
            maps[r,t]=z
        for pair in ((0,1),(0,2),(1,2)):
            v=[(i,x) for i,x in enumerate(maps[pair]) if x is not None]
            for i,(b1,(a1,t1)) in enumerate(v):
                for b2,(a2,t2) in v[i+1:]:
                    if (t2-t1)%math.gcd((a1-a2)%P,P)==0:return {'length':4,'side':side,'blocks':[b1,b2]}
        if upto<6:continue
        a01,a12,a20=maps[(0,1)],maps[(1,2)],maps[(2,0)]
        for i,x in enumerate(a01):
            if x is None:continue
            a1,b1=x
            for j,y in enumerate(a12):
                if y is None or j==i:continue
                a2,b2=y
                am=a2*a1%P;bm=(a2*b1+b2)%P
                for k,z in enumerate(a20):
                    if z is None or k==i or k==j:continue
                    a3,b3=z
                    if (a3*bm+b3)%math.gcd((a3*am-1)%P,P)==0:
                        return {'length':6,'side':side,'blocks':[i,j,k]}
    return None


def pick_F_multipliers_and_offsets(rng,P,arm):
    a,_=choose_multipliers(rng,P,arm)
    if arm in ('one_mod3','one_mod12'):
        b=[rng.randrange(P//3)*3 for _ in range(6)] if P%3==0 else [rng.randrange(P) for _ in range(6)]
    elif arm=='valuation_mixed' and P%3==0 and rng.randrange(2):
        b=[3*rng.randrange(P//3) for _ in range(6)]
    else:b=[rng.randrange(P) for _ in range(6)]
    return a,b


def sequential_F_then_G(rng,P,arm,girth,per_G_trials=30,recursion_budget=450):
    a,b=pick_F_multipliers_and_offsets(rng,P,arm)
    g={'a':a,'b':b,'c':[None]*6,'d':[None]*6}
    # No future G can eliminate a cycle formed entirely by F blocks.
    if partial_short_cycles(g,P,girth):return None,'F_CYCLE'
    samplers=[]
    for j in range(6):
        rows=[]
        for i in range(6):
            if (i+j)%6==3:continue
            # Unknown u=c_j-1, d=d_j: (a_i-1)d - b_i u == 0.
            rows.append([-b[i],a[i]-1])
        samplers.append(KernelSampler(rows,P))
    budget=[recursion_budget]
    def dfs(j,any_latent):
        if j==6:
            return (any_latent and psi3_nonzero(g,P)), 'DONE'
        tried=set()
        for _ in range(per_G_trials):
            budget[0]-=1
            if budget[0]<0:return False,'BUDGET'
            u,d=samplers[j].sample(rng)
            c=(u+1)%P
            if math.gcd(c,P)!=1:continue
            if (c,d) in tried:continue
            tried.add((c,d))
            g['c'][j]=c;g['d'][j]=d
            if partial_short_cycles(g,P,girth) is None:
                i=(3-j)%6
                comm=((a[i]-1)*d-(c-1)*b[i])%P
                ok,_=dfs(j+1,any_latent or bool(comm))
                if ok:return True,'ACCEPT'
            g['c'][j]=None;g['d'][j]=None
        return False,'BACKTRACK'
    ok,reason=dfs(0,False)
    if not ok:return None,reason
    assert all(x is not None for k in ('c','d') for x in g[k])
    return g,'ACCEPT'

def apply_partial_backtracking(rng,sampler,rounds):
    # Once a,c are fixed, each draw from the exact A-nullspace samples b,d
    # sequentially. Rejections trigger retry; at a bound, abandon a,c.
    for _ in range(rounds):
        x=sampler.sample(rng)
        yield {'b':x[:6],'d':x[6:]}


def canonical_digest(g):
    return hashlib.sha256(json.dumps(g,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def choose_arm_ucb1(stats,trial,rng):
    # A practical UCB1-style heuristic. The paper does not prescribe exact UCB1.
    for arm in ARMS:
        if stats[arm]['choices']==0:return arm
    return max(ARMS,key=lambda a:stats[a]['reward']/stats[a]['choices']+
               math.sqrt(2*math.log(max(trial,2))/stats[a]['choices'])+rng.random()*1e-7)


def strict_checks(g,P):
    if any(math.gcd(x,P)!=1 for key in ('a','c') for x in g[key]):return 'NONUNIT'
    if any(commutator(g,i,j,P) for i,j in ACTIVE):return 'A_FAIL'
    if not any(commutator(g,i,j,P) for i,j in LATENT):return 'B_FAIL'
    if not psi3_nonzero(g,P):return 'PSI3_ZERO'
    cyc=short_cycles(g,P,6)
    return 'C'+str(cyc['length']) if cyc else 'ACCEPT'


def research_checks(g,P):
    """Research A30, relaxed B over any free pair, and C4 only.

    Psi_3 checks physical nonorthogonality in addition to the free-pair rule.
    Does NOT inspect/reject six-cycles.
    """
    if any(math.gcd(x,P)!=1 for key in ('a','c') for x in g[key]):return 'NONUNIT'
    if any(commutator(g,i,j,P) for i,j in ACTIVE):return 'A30_FAIL'
    if not any(commutator(g,i,j,P) for i,j in LATENT):return 'B_FREE_FAIL'
    if not psi3_nonzero(g,P):return 'PSI3_ZERO'
    cyc=short_cycles(g,P,upto=4)
    return 'C4_FAIL' if cyc else 'ACCEPT'


def search(P,count,max_attempts,draws_per_slope,rng_seed,out,require_girth8=False,exclude_historical=True,progress=1000,resume=False,method="ac_first"):
    rng=random.Random(rng_seed)
    stats={a:{'choices':0,'reward':0,'accepted':0,'b_hits':0,'c4_hits':0,'c6_hits':0} for a in ARMS}
    counts=Counter();accepted=[];seen=set();start=time.monotonic();start_trial=0
    ckpt=out/'checkpoint.json'
    config={'condition_profile':'RESEARCH_A30_BFREE_C4', 'P':P,'rng_seed':rng_seed,'draws_per_slope':draws_per_slope,
            'require_girth8':require_girth8,'exclude_historical':exclude_historical,'method':method}
    if resume:
        if not ckpt.exists():raise FileNotFoundError(f'No checkpoint at {ckpt}')
        previous=json.loads(ckpt.read_text(encoding='utf8'))
        if previous['config']!=config:raise ValueError('Resume options disagree with checkpoint')
        start_trial=previous['completed_trials']
        st=previous['rng_state']
        rng.setstate((st[0],tuple(st[1]),st[2]))
        stats=previous['arm_stats'];counts=Counter(previous['counts'])
        accepted=previous['accepted'];seen=set(previous['seen_hashes'])
        print('RESUME',start_trial,'accepted',len(accepted),flush=True)
    def save_checkpoint(trial):
        ck={'config':config,'completed_trials':trial,'rng_state':rng.getstate(),
            'arm_stats':stats,'counts':dict(counts),'accepted':accepted,
            'seen_hashes':sorted(seen)}
        tmp=ckpt.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(ck,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8')
        tmp.replace(ckpt)
    def periodic(trial):
        if progress and trial%progress==0:
            save_checkpoint(trial)
            print('PROGRESS',trial,'found',len(accepted),'B_hits',sum(v['b_hits'] for v in stats.values()),
                  'C4_fail',counts['C4_fail'],'C6_fail',counts['C6_fail'],
                  'F_cycle',counts['F_G_F_CYCLE'],
                  'secs',round(time.monotonic()-start,1),flush=True)
    unique_slopes={tuple(v for k in ('a','c') for v in r['seed'][k]) for r in accepted}
    # The paper's P=768 reference table is verification only, never used to seed search.
    trial=start_trial
    for trial in range(start_trial+1,max_attempts+1):
        arm=choose_arm_ucb1(stats,trial,rng)
        stats[arm]['choices']+=1
        if method=='f_then_g':
            full,status=sequential_F_then_G(rng,P,arm,6 if require_girth8 else 4,
                         per_G_trials=max(8,draws_per_slope),
                         recursion_budget=max(100,30*draws_per_slope))
            if full is None:
                counts['F_G_'+status]+=1;periodic(trial);continue
            a,c=full['a'],full['c']
            candidates=[{'b':full['b'],'d':full['d']}]
        else:
            a,c=choose_multipliers(rng,P,arm)
            candidates=None
        # If a,c are identical to known 18 multipliers mod 96, skip their +96 orbits.
        if exclude_historical and P==192 and (tuple(x%96 for x in a),tuple(x%96 for x in c)) == (
            tuple(x%96 for x in (5,157,145,1,73,169)),
            tuple(x%96 for x in (145,97,169,1,85,121))):
            counts['historical_slopes_skip']+=1
            periodic(trial)
            continue
        if candidates is None:
            sampler=KernelSampler(active_matrix(a,c,P),P)
            candidates=apply_partial_backtracking(rng,sampler,draws_per_slope)
        reward=0
        for partial in candidates:
            g={'a':a,'b':partial['b'],'c':c,'d':partial['d']}
            assert not any(commutator(g,i,j,P) for i,j in ACTIVE),'modular sampler A violation'
            if not any(commutator(g,i,j,P) for i,j in LATENT):
                counts['B_fail']+=1;continue
            stats[arm]['b_hits']+=1
            if not psi3_nonzero(g,P):
                counts['psi3_zero']+=1;continue
            # Cycle checks are cheap; do not build full matrices here.
            cyc=short_cycles(g,P,6 if require_girth8 else 4)
            if cyc:
                counts['C%d_fail'%cyc['length']]+=1
                if cyc['length']==4:stats[arm]['c4_hits']+=1
                else:stats[arm]['c6_hits']+=1
                continue
            if tuple(v for k in ('a','c') for v in g[k]) in unique_slopes:
                counts['duplicate_multiplier_arrays']+=1;continue
            h=canonical_digest(g)
            if h in seen:counts['duplicate']+=1;continue
            seen.add(h)
            unique_slopes.add(tuple(v for k in ('a','c') for v in g[k]))
            # A standalone solution can be audited by strict_checks, and saved immediately.
            assert (strict_checks(g,P) if require_girth8 else research_checks(g,P))=='ACCEPT'
            seed={'id':f'KASAI_SEQ_{len(accepted)+1:04d}', 'P':P,'J':3,'L':12,
                  'seed':g,'sha256':h,'generator':arm,'slope_trial':trial,
                  'checks':{'A30':True,'B_relaxed_free_any':True,'Psi3_nonzero':True,
                            'C4_free':True,'C6_allowed':not require_girth8,
                            'C6_free':require_girth8,'girth_lower_bound':8 if require_girth8 else 6},
                  'status':'RESEARCH_A30_BFREE_C4_PASS'}
            accepted.append(seed)
            (out/(seed['id']+'.json')).write_text(json.dumps(seed,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
            print('FOUND',seed['id'],'arm',arm,'trial',trial,'a',a,'c',c,flush=True)
            reward+=1
            if len(accepted)>=count:break
        stats[arm]['accepted']+=reward
        stats[arm]['reward']+=min(reward,1)
        periodic(trial)
        if len(accepted)>=count:break
    save_checkpoint(trial)
    report={'scope':'Independent research-relaxed A30+B_free+C4 search; own UCB1 + modular CRT implementation',
            'condition_profile':'RESEARCH_A30_BFREE_C4' if not require_girth8 else 'KASAI_STRICT_GIRTH8',
            'P':P,'J':3,'L':12,'method':method,'requested':count,'found':len(accepted),'attempted_slope_sets':trial,
            'draws_per_slope':draws_per_slope,'rng_seed':rng_seed,'require_girth8':require_girth8,
            'counts':dict(counts),'arms':stats,'results':accepted,
            'caveats':['ABC not d>=14','W6 assessment is outside this generator',
                       'not finding a seed is not an impossibility proof',
                       'general code inequivalence not proven']}
    (out/'summary.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    with (out/'coefficients.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.writer(f)
        writer.writerow(['id','P','arm','trial']+[f'{v}{i}' for v in ('a','b','c','d') for i in range(6)]+['sha256','ABC_status'])
        for z in accepted:
            writer.writerow([z['id'],P,z['generator'],z['slope_trial']]+[x for v in ('a','b','c','d') for x in z['seed'][v]]+[z['sha256'],'KASAI_GIRTH8_PASS' if require_girth8 else 'RESEARCH_A30_BFREE_C4_PASS'])
    return report


def selftest():
    import itertools
    rng=random.Random(476)
    for P in (12,24,64,96,192,768):
        for j in range(8):
            m=[[rng.randrange(P) for _ in range(5)] for __ in range(10)]
            ks=KernelSampler(m,P)
            for _ in range(20):
                x=ks.sample(rng)
                assert all(sum(a*b for a,b in zip(row,x))%P==0 for row in m),'kernel error'
    paper={'a':[763,679,397,61,697,373],'b':[435,69,330,18,612,246],
           'c':[289,257,625,41,193,449],'d':[496,640,200,524,672,672]}
    assert strict_checks(paper,768)=='ACCEPT',(strict_checks(paper,768),)
    assert research_checks(paper,768)=='ACCEPT'
    for test_seed in [{'a':[65,1,1,1,1,1],'b':[0]*6,'c':[1]*6,'d':[0,0,0,1,0,0]}]:
        assert all(commutator(test_seed,i,j,192)==0 for i,j in ACTIVE)
    print('SELFTEST=PASS CRT_KERNEL_RANDOM_6_MODULI PAPER_768_GIRTH8_ABC',flush=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--P',type=int,default=192)
    ap.add_argument('--method',choices=['ac_first','f_then_g'],default='ac_first',
                    help='f_then_g generates individual F and G APMs with backtracking')
    ap.add_argument('--count',type=int,default=10)
    ap.add_argument('--max-attempts',type=int,default=10000)
    ap.add_argument('--draws-per-slope',type=int,default=16)
    ap.add_argument('--rng-seed',type=int,default=20261104)
    ap.add_argument('--out',type=Path,default=Path('runs_kasai_seq'))
    ap.add_argument('--progress',type=int,default=1000)
    ap.add_argument('--resume',action='store_true',help='Resume deterministic RNG and report from out/checkpoint.json')
    ap.add_argument('--self-test',action='store_true')
    ap.add_argument('--girth6-only',action='store_true',help='Legacy alias: C4 only (default for research profile)')
    ap.add_argument('--require-girth8',action='store_true',help='Optional paper-style strict C4 and C6, not recommended for this task')
    args=ap.parse_args()
    if args.self_test:selftest();return
    if args.P<4 or args.count<1 or args.max_attempts<1 or args.draws_per_slope<1:ap.error('positive args required')
    args.out.mkdir(parents=True,exist_ok=True)
    rep=search(args.P,args.count,args.max_attempts,args.draws_per_slope,args.rng_seed,args.out,
               require_girth8=args.require_girth8,progress=args.progress,resume=args.resume,method=args.method)
    print('FINAL',rep['found'],'/',rep['requested'],'P',args.P,'profile',rep['condition_profile'],'B_hits',sum(v['b_hits'] for v in rep['arms'].values()),flush=True)

if __name__=='__main__':main()
