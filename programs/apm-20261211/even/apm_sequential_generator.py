"""Randomized one-APM-at-a-time A30/B/Psi3/C4 construction.
No fixed slope pools; finite search budgets are not impossibility proofs.
"""
from functools import lru_cache
from collections import Counter
import math
import kasai_sequential_search as K

@lru_cache(maxsize=8)
def domain(P):
    return tuple((a,b) for a in K.units(P) for b in range(P))

@lru_cache(maxsize=256)
def centralizer(P,a,b):
    # Solve (a-1)d=(c-1)b mod P exactly for each unit c.
    h=math.gcd(a-1,P); q=P//h
    inv=pow((a-1)//h,-1,q) if q>1 else 0
    result=set()
    for c in K.units(P):
        rhs=(c-1)*b
        if rhs%h:continue
        d0=(rhs//h*inv)%q
        result.update((c,d) for d in range(d0,P,q))
    return frozenset(result)

@lru_cache(maxsize=8)
def full_domain(P):
    return frozenset(domain(P))

def sequential_attempt(rng,P,node_budget=1200,branch_limit=20):
    """Pick a random latent witness, then MRV + forward checking + backtrack.
    A complete untruncated search for all witnesses covers the admissible family;
    this randomized resource-bounded implementation does not claim completeness.
    """
    full=full_domain(P)
    i=rng.randrange(6); j=(3-i)%6
    w=(i,6+j)
    # Latent witness enforced as noncommutation; other latent edges unrestricted.
    active={(x,6+y) for x,y in K.ACTIVE}
    neighbors=[[] for _ in range(12)]
    for x,y in sorted(active|{w}):
        neighbors[x].append((y,(x,y)==w));neighbors[y].append((x,(x,y)==w))
    g={k:[None]*6 for k in 'abcd'}
    assigned={}; stats=Counter(); nodes=0
    def put(v,pair):
        a,b=pair if pair is not None else (None,None)
        keys='ab' if v<6 else 'cd'; g[keys[0]][v%6]=a;g[keys[1]][v%6]=b
    def dfs(domains):
        nonlocal nodes
        if not domains:
            if K.psi3_nonzero(g,P):return True
            stats['PSI3_ZERO']+=1;return False
        if nodes>=node_budget:return False
        # Force witness endpoints first; then pick a most constrained slot.
        if not assigned: v=w[0] if rng.randrange(2)==0 else w[1]
        elif len(assigned)==1:v=w[1] if w[0] in assigned else w[0]
        else:
            m=min(map(len,domains.values()));v=rng.choice([v for v in domains if len(domains[v])==m])
        candidates=sorted(domains[v]);rng.shuffle(candidates)
        for pair in candidates[:branch_limit]:
            if nodes>=node_budget:break
            nodes+=1;put(v,pair);assigned[v]=pair
            if K.partial_short_cycles(g,P,4):stats['C4_FAIL']+=1
            else:
                child={u:d for u,d in domains.items() if u!=v}
                if any(u in child for u,_ in neighbors[v]):
                    compatible=centralizer(P,*pair)
                    for u,noncomm in neighbors[v]:
                        if u in child:
                            child[u]=child[u]-compatible if noncomm else child[u]&compatible
                if all(child.values()):
                    if dfs(child):return True
                else:stats['EMPTY_DOMAIN']+=1
            assigned.pop(v);put(v,None)
        stats['BACKTRACK']+=1
        return False
    ok=dfs({v:full for v in range(12)})
    stats['nodes']=nodes
    if not ok:
        stats['BUDGET' if nodes>=node_budget else 'RESTART']+=1
        return None,stats
    assert K.research_checks(g,P)=='ACCEPT'
    return g,stats
