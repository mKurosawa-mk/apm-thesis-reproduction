#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Exact W<=18 affine obstruction-condition solver for double-cover CSS codes.

Does NOT enumerate coefficient-direction assignments to test code distances.
It constructs GF(2) affine loci of low-weight logical obstructions and
subtracts those loci, including the full stabilizer quotient branch.

A positive certificate requires a verified, complete base-kernel catalog up to
the requested threshold, successful exhaustive correction supports, and C audit.

Python 3.12 stdlib only. --self-test, --example, --input, --output.
"""
from __future__ import annotations
import argparse, collections, hashlib, itertools, json, math, pathlib, os, sys, tempfile
from dataclasses import dataclass

THRESHOLD=12
_ROW_AFFINE_MAX_VECTORS=100_000

class ResourceLimit(RuntimeError):
    """Exact high-weight combinatorial condition generation exceeded a declared bound."""



def bit_positions(mask):
    while mask:
        lo=mask & -mask
        yield lo.bit_length()-1
        mask ^=lo


def row_basis(rows):
    basis={}
    for r in rows:
        v=r
        while v:
            p=v.bit_length()-1
            if p in basis:v^=basis[p]
            else:basis[p]=v; break
    return basis


def reduce(v,basis):
    for p in sorted(basis, reverse=True):
        if (v>>p)&1:v^=basis[p]
    return v


def echelon_with_reps(vectors,indices):
    basis={}
    for v0,idx in zip(vectors,indices):
        v=v0; rep=1<<idx
        for p in sorted(basis,reverse=True):
            if (v>>p)&1:
                bv,br=basis[p];v^=bv;rep^=br
        if v:basis[v.bit_length()-1]=(v,rep)
    return basis


def partial_repr(v,basis):
    rep=0
    for p in sorted(basis,reverse=True):
        if (v>>p)&1:
            bv,br=basis[p];v^=bv;rep^=br
    return rep,v


def cols_from_rows(rows,n):
    out=[0]*n
    for i,row in enumerate(rows):
        for j in bit_positions(row):out[j] |= 1<<i
    return out


def matvec(cols,v):
    acc=0
    for j in bit_positions(v):acc ^=cols[j]
    return acc


def rowsum(rows,mask):
    acc=0
    for j in bit_positions(mask):acc^=rows[j]
    return acc


def dependencies(vectors):
    b={}; dep=[]
    for i,v0 in enumerate(vectors):
        v=v0;rep=1<<i
        while v:
            q=v.bit_length()-1
            if q not in b:b[q]=(v,rep);break
            v^=b[q][0];rep^=b[q][1]
        else:dep.append(rep)
    return dep


@dataclass(frozen=True)
class Space:
    """A system of XOR equations on s bit variables (not a list of e)."""
    s:int
    eqs:tuple=()

    @staticmethod
    def _insert(rows,mask,rhs,s):
        """Insert into descending-pivot echelon rows, in place.

        Return insertion index, -1 for redundant, -2 for contradiction.
        Preserve the old triangular representation (including record order).
        """
        v=int(mask); t=int(rhs)&1
        if v<0 or v>>s:raise ValueError('equation variable outside direction dimension')
        for p,m,b in rows:
            if (v>>p)&1:v^=m;t^=b
            if not v:return -2 if t else -1
        if not v:return -2 if t else -1
        p=v.bit_length()-1
        i=0
        while i<len(rows) and rows[i][0]>p:i+=1
        rows.insert(i,(p,v,t));return i

    def add(self,mask,rhs):
        rows=list(self.eqs); i=self._insert(rows,mask,rhs,self.s)
        return None if i==-2 else self if i==-1 else Space(self.s,tuple(rows))

    def add_many(self,eqs):
        rows=list(self.eqs);changed=False
        for a,b in eqs:
            i=self._insert(rows,a,b,self.s)
            if i==-2:return None
            changed |= i>=0
        return Space(self.s,tuple(rows)) if changed else self

    def intersect(self,other):
        assert self.s==other.s
        return self.add_many((m,b) for _,m,b in other.eqs)

    def partition(self,bad):
        """(self minus bad, self intersect bad), exact disjoint partition.

        If intersection is empty, keep self intact, even if earlier equations
        would have split it. For a new independent equation its opposite
        branch has exactly the same reduced mask and flipped RHS.
        """
        if bad is None:return [self],None
        assert self.s==bad.s
        rows=list(self.eqs); pieces=[]
        for _,a,b in bad.eqs:
            i=self._insert(rows,a,b,self.s)
            if i==-2:return [self],None
            if i>=0:
                p,m,t=rows[i]
                pieces.append(Space(self.s,tuple(rows[:i])+((p,m,t^1),)+tuple(rows[i+1:])))
        return pieces,Space(self.s,tuple(rows)) if pieces else self

    def subtract(self,bad):
        return self.partition(bad)[0]

    def point(self):
        x=0
        for p,mask,rhs in sorted(self.eqs):
            if rhs ^ ((mask&x).bit_count()&1):x|=1<<p
        return x

    def size_log2(self):return self.s-len(self.eqs)


def locus_for_vector(base,effects,target,s):
    """Return equations base XOR sum(e_i*effects_i)=target."""
    want=base ^ target
    # Bit-column transpose of affine GF2 map into the syndrome/quotient space.
    nonzero=want
    for v in effects:nonzero|=v
    constraints=[]
    for j in bit_positions(nonzero):
        row=0
        for i,v in enumerate(effects):
            if (v>>j)&1:row |= 1<<i
        constraints.append((row,(want>>j)&1))
    return Space(s).add_many(constraints)


def uniq_spaces(spaces):
    return list({p.eqs:p for p in spaces}.values())


def canonical_space(sp):
    """Unique reduced echelon equation system for a nonempty affine space."""
    rows=list(sp.eqs)
    for i in range(len(rows)-1,-1,-1):
        p,m,b=rows[i]
        for j in range(i):
            q,a,t=rows[j]
            if (a>>p)&1:rows[j]=(q,a^m,t^b)
    return Space(sp.s,tuple(rows))


def compact_union(spaces,limit=32):
    """Exact bounded compression; no assignment enumeration.

    Equal/contained spaces can be dropped. Two distinct cosets of the
    same direction subspace have affine union over GF(2). Limit bounds
    the quadratic containment work, never the represented solution set.
    """
    spaces=uniq_spaces(spaces)
    if len(spaces)<2 or len(spaces)>limit:return spaces
    current={p.eqs:p for sp in spaces for p in [canonical_space(sp)]}
    while True:
        groups={};merged=False
        for sp in current.values():
            key=tuple(m for _,m,b in sp.eqs)
            if key not in groups:groups[key]=sp;continue
            other=groups[key]
            # Choose a differing equation; all remaining equations with
            # differing RHS are XORed with it, then drop the chosen one.
            j=next(j for j,(a,b) in enumerate(zip(sp.eqs,other.eqs)) if a[2]!=b[2])
            _,m0,b0=sp.eqs[j];eq=[]
            for i,((_,m,b),(_,_,c)) in enumerate(zip(sp.eqs,other.eqs)):
                if i==j:continue
                eq.append((m^m0,b^b0) if b!=c else (m,b))
            parent=canonical_space(Space(sp.s).add_many(eq))
            del current[sp.eqs];del current[other.eqs];current[parent.eqs]=parent
            merged=True;break
        if not merged:break
    # Larger sets first; exact containment by implication of equations.
    kept=[]
    for sp in sorted(current.values(),key=lambda a:len(a.eqs)):
        if any(len(big.eqs)<len(sp.eqs) and sp.intersect(big)==sp for big in kept):continue
        kept.append(sp)
    return kept


def intersect_union(pieces,branches):
    # Compact the witness disjunction before multiplying by safe pieces.
    branches=compact_union(branches)
    return compact_union(v for a in pieces for b in branches if (v:=a.intersect(b)) is not None)


def subtract_space(pieces,bad):
    if bad is None:return pieces
    return uniq_spaces(x for a in pieces for x in a.subtract(bad))


def conditional_union(pieces,loc,good):
    """Keep outside loc, or inside loc AND in one good locus."""
    outside=[];inside=[]
    for a in pieces:
        out,hit=a.partition(loc);outside.extend(out)
        if hit is not None:inside.append(hit)
    return compact_union(itertools.chain(outside,intersect_union(inside,good)))


def collision_supports_exact(outside, classes, target, budget):
    """Meet-in-the-middle for R of size <=3; exact combinations otherwise."""
    if budget < 0:return
    if target==0:yield ()
    if budget==0:return
    for j in outside:
        if classes[j]==target:yield (j,)
    if budget==1:return
    single={}
    for j in outside:
        for i in single.get(target^classes[j],()):yield (i,j)
        single.setdefault(classes[j],[]).append(j)
    if budget==2:return
    # O(n) auxiliary entries instead of an O(n^2) pair table. For each
    # final j and middle k, only i<k in the complementary class can qualify.
    # Position indices preserve the old order (j, k, i), even for unsorted input.
    from bisect import bisect_left
    ordered=list(outside)
    positions={}
    for pos,j in enumerate(ordered):positions.setdefault(classes[j],[]).append(pos)
    for jp,j in enumerate(ordered):
        want=target^classes[j]
        for kp in range(jp):
            k=ordered[kp]
            matches=positions.get(want^classes[k],())
            stop=bisect_left(matches,kp)
            for ip in range(stop):yield (ordered[matches[ip]],k,j)
    if budget==3:return
    for size in range(4,budget+1):
        for tup in itertools.combinations(outside,size):
            klass=0
            for j in tup:klass^=classes[j]
            if klass==target:yield tup

def pow2_span(vectors,hard_limit=14):
    basis=row_basis(vectors)
    vecs=list(basis.values())
    if hard_limit and len(vecs)>hard_limit:raise RuntimeError(f'Kernel dimension {len(vecs)}>limit={hard_limit}; no result certified')
    acc=[0]
    for v in vecs:acc += [x^v for x in acc]
    return acc


def local_kernel_basis(Bbar, S, sub_basis=None):
    """Canonical independent GF(2) basis of ker(Bbar restricted to S).

    Vectors are n-bit masks supported on S. No 2**nullity enumeration.
    The exact quotient theorem requires v0 and these basis vectors to be
    absorbed, NOT all 2**nullity local solutions separately.
    """
    if sub_basis is None:
        sub_basis=echelon_with_reps([Bbar[j] for j in S],S)
    relations=[(1<<j) ^ partial_repr(Bbar[j],sub_basis)[0] for j in S]
    return tuple(sorted(row_basis(relations).values()))


def basis_absorption_suffices(v0, basis, space_basis):
    """Exact F2 subspace criterion: v0+span(basis) subseteq span(space_basis)."""
    return (reduce(v0,space_basis)==0 and
            all(reduce(e,space_basis)==0 for e in basis))


def make_catalog(model,mode='given',max_n=22,threshold=THRESHOLD):
    n=model['n']
    if mode=='full':
        if n>max_n:raise ValueError(f'Exhaustive reference catalog n={n} > --small-n-max={max_n}; use proved rooted catalog')
        catalogs={}
        for side in ('X','Z'):
            opposite='Z' if side=='X' else 'X'
            col=model['colsB'][opposite]
            out=[]
            for w in range(1,min(n,threshold)+1):
                for tup in itertools.combinations(range(n),w):
                    x=sum(1<<j for j in tup)
                    if matvec(col,x)==0:out.append(x)
            catalogs[side]=out
        return catalogs,True,'INDEPENDENT_EXHAUSTIVE_SMALL_N'
    data=model.get('catalog_data',{})
    catalogs={}
    for side in ('X','Z'):
        values=data.get(side,[])
        arr=[]
        for q in values:
            if isinstance(q,list):v=sum(1<<j for j in q)
            elif isinstance(q,str):v=int(q,0)
            elif isinstance(q,int):v=q
            else:raise ValueError(f'Bad {side} kernel record')
            if v <=0 or v>>n or v.bit_count()>threshold:raise ValueError(f'Invalid {side} kernel record: {q}')
            opposite='Z' if side=='X' else 'X'
            if matvec(model['colsB'][opposite],v):raise ValueError(f'{side} candidate not in ker(B_opp)')
            arr.append(v)
        if len(set(arr))!=len(arr):raise ValueError(f'{side} catalog contains duplicates')
        catalogs[side]=arr
    return catalogs,False,'EXTERNAL_UNVERIFIED_COMPLETENESS' if model.get('catalog_complete') else 'PARTIAL_CATALOG'


def parse_int(v):return int(v,0) if isinstance(v,str) else int(v)


def parse_model(data):
    # The numerical generator and matrix interface share the same solver.
    if 'seed' in data:
        d=generate_seed_model(data)
    else:d=data.copy()
    n=int(d['n']);s=int(d['s']);m=int(d['m'])
    if n<1 or m<1 or s<1:raise ValueError('n,m,s must be positive')
    out={'n':n,'m':m,'s':s,'seed_config':d.get('seed_config'),
         'catalog_data':d.get('catalog',{}),'catalog_complete':bool(d.get('catalog_complete',False)),
         'catalog_provenance':d.get('catalog_provenance'),
         'catalog_verified_by_program':bool(d.get('catalog_verified_by_program',False))}
    for side in ('X','Z'):
        b=[parse_int(x) for x in d[f'B_{side}_rows']]
        t=[parse_int(x) for x in d[f'T_{side}_0_rows']]
        dirs=[[parse_int(x) for x in v] for v in d[f'T_{side}_direction_rows']]
        if len(b)!=m or len(t)!=m or len(dirs)!=s or any(len(x)!=m for x in dirs):
            raise ValueError(f'Invalid matrix shape for {side}')
        if any(x<0 or x>>n for rows in [b,t]+dirs for x in rows):
            raise ValueError(f'Invalid matrix row bit for {side}')
        out['B'+side]=b;out['T'+side+'0']=t;out['T'+side+'d']=dirs
    out['colsB']={side:cols_from_rows(out['B'+side],n) for side in ('X','Z')}
    out['w13_required']=not all(col.bit_count()%2==1 for side in ('X','Z') for col in out['colsB'][side])
    out['colsT']={side:[cols_from_rows(out['T'+side+'0'],n)]
                 +[cols_from_rows(t,n) for t in out['T'+side+'d']] for side in ('X','Z')}
    # CSS for double cover: Bx*Bz^T=0 and Bx*Tz(e)^T + Tx(e)*Bz^T=0.
    for bx in out['BX']:
        for bz in out['BZ']:
            if (bx&bz).bit_count()%2:raise ValueError('Base CSS B_X B_Z^T != 0 (cannot be fixed by e)')
    css_eq=[]
    for bx,tx0,*txd in zip(out['BX'],out['TX0'],*out['TXd']):
        for bz,tz0,*tzd in zip(out['BZ'],out['TZ0'],*out['TZd']):
            c=(bx&tz0).bit_count()+(tx0&bz).bit_count()
            mask=sum((1<<i) for i,(ax,az) in enumerate(zip(txd,tzd))
                     if ((bx&az).bit_count()+(ax&bz).bit_count())%2)
            css_eq.append((mask,c&1))
    css=Space(s).add_many(css_eq)
    out['css_space']=css
    # Fully specify the target coefficient family: no outside-U assertion.
    if 'required_equations' in d and css is not None:
        css=css.add_many([(parse_int(a),parse_int(b)) for a,b in d['required_equations']])
        out['css_space']=css
    return out


def generate_seed_model(data):
    """Kasai-type APM map for L=2Q with even P; P=2 mod 4 permits only translation toggles.

    Allows all independent +P/2 coefficient toggles unless user groups them.
    The changed family may include geometries that violate other A/B/C
    conditions; those constraints require separate guards.
    """
    J,L,P=(int(data[x]) for x in ('J','L','P'))
    if J<1 or L<2 or L%2 or P<4 or P%2:
        raise ValueError('Require J>=1, even L, even P (half-lift affine convention)')
    q=L//2;h=P//2
    g={a:tuple(int(v) for v in data['seed'][a]) for a in 'abcd'}
    if any(len(v)!=q or any(not 0<=x<P for x in v) for v in g.values()):raise ValueError('Seed coefficients require Q=L/2 entries in [0,P)')
    if any(math.gcd(x,P)!=1 for a in ('a','c') for x in g[a]):raise ValueError('Seed a,c must be invertible mod P')
    choices=data.get('directions')
    if choices is None:choices=[[f'{k}{i}'] for k in ('bd' if P%4 else 'abcd') for i in range(q)]
    if not isinstance(choices,list) or not choices:raise ValueError('directions must be a non-empty list of lists')
    allowed={f'{k}{i}' for k in 'abcd' for i in range(q)}
    for part in choices:
        if not part or len(set(part))!=len(part) or any(tag not in allowed for tag in part):
            raise ValueError('invalid or empty toggle direction')
    if P%4 and any(tag[0] in 'ac' for part in choices for tag in part):
        raise ValueError('P=2 mod 4 requires translation-only half-period directions (b,d)')
    def changed(mask):
        a={k:list(v) for k,v in g.items()}
        for i,items in enumerate(choices):
            if mask>>i&1:
                for label in items:
                    k=label[0];j=int(label[1:]);a[k][j]=(a[k][j]+h)%P
        return a
    def full_rows(geom,side):
        rows=[0]*(J*P)
        for b in range(L):
            t=b%q
            for r in range(J):
                if side=='X':
                    idx=(r-t)%q; ak,bk=('c','d') if b<q else ('a','b')
                    a=geom[ak][idx];c=geom[bk][idx];ainv=pow(a,-1,P)
                    alpha=ainv;beta=(-ainv*c)%P
                else:
                    idx=(t-r)%q; ak,bk=('a','b') if b<q else ('c','d')
                    alpha=geom[ak][idx];beta=geom[bk][idx]
                for x in range(P):
                    rows[r*P+(alpha*x+beta)%P] |= 1<<(b*P+x)
        return rows
    def split(rows):
        half=P//2;n=L*half
        def half_row(r):
            a=b=0
            for pos in bit_positions(r):
                block,x=divmod(pos,P)
                z=1<<(block*half+x%half)
                if x<half:a^=z
                else:b^=z
            return a,b
        B=[];T=[]
        for r in range(J):
            for x in range(half):
                a,b=half_row(rows[r*P+x]);c,d=half_row(rows[r*P+half+x])
                if c!=b or d!=a:raise ValueError('Double-cover identity is violated')
                B.append(a^b);T.append(b)
        return B,T
    base={}
    for side in ('X','Z'):
        rows=full_rows(g,'Z' if side=='X' else 'X')
        base[side]=split(rows)
    dirs={side:[] for side in ('X','Z')}
    for i in range(len(choices)):
        alt=changed(1<<i)
        for side in ('X','Z'):
            b,t=split(full_rows(alt,'Z' if side=='X' else 'X'))
            if b!=base[side][0]:raise ValueError('P/2 base changes across direction')
            dirs[side].append([a^v for a,v in zip(base[side][1],t)])
    # Mixed-toggle sanity check: h^2=0 for full_half; fixed unit slopes for translation_half.
    for mask in {0,(1<<len(choices))-1, (1<<len(choices)//2)-1}:
        for side in ('X','Z'):
            b,t=split(full_rows(changed(mask),'Z' if side=='X' else 'X'))
            prediction=list(base[side][1])
            for i in bit_positions(mask):prediction=[a^v for a,v in zip(prediction,dirs[side][i])]
            if b!=base[side][0] or t!=prediction:
                raise ValueError('Affine change of T(e) failed for mixed direction')
    out={'n':L*P//2,'m':J*P//2,'s':len(choices),
         'seed_config':{'J':J,'L':L,'P':P,'seed':{k:list(v) for k,v in g.items()},'directions':choices},
         'catalog':data.get('catalog',{}),'catalog_complete':data.get('catalog_complete',False),
         'catalog_provenance':data.get('catalog_provenance'),
         'catalog_verified_by_program':data.get('catalog_verified_by_program',False),
         'required_equations':data.get('required_equations',[])}
    for side in ('X','Z'):
        out[f'B_{side}_rows']=base[side][0]
        out[f'T_{side}_0_rows']=base[side][1]
        out[f'T_{side}_direction_rows']=dirs[side]
    return out


def atomic_checkpoint(path,obj):
    p=pathlib.Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=p.parent,delete=False,prefix='.apm-',suffix='.tmp') as f:
        json.dump(obj,f,separators=(',',':'));f.write('\n');temp=f.name
    os.replace(temp,p)


def doubled_images(t0, directions, dependencies, rowspace):
    return [(reduce(rowsum(t0,k),rowspace),
             [reduce(rowsum(t,k),rowspace) for t in directions]) for k in dependencies]


def doubled_loci(word, rowspace, images, dimension):
    projected = reduce(word, rowspace)
    return [locus for base, effects in images
            if (locus := locus_for_vector(projected ^ base,effects,0,dimension)) is not None]


def analyze(model,catalogs,max_kernel_dim=12,progress_every=10,condition_sink=None,
            checkpoint=None,signature=None,threshold=THRESHOLD,
            max_raw_corrections=20_000_000):
    """Incrementally intersect ALL recorded avoidance conditions.

    The checkpoint records exactly which BASE kernel words were processed;
    adding new certified rooted supports preserves every prior condition.
    Hence partial checks can prove impossibility without restarting after
    subsequent roots, but existence requires complete rooted catalogs.
    """
    s,n=model['s'],model['n']
    safe=[] if model['css_space'] is None else [model['css_space']]
    stat=collections.Counter();first_trace=[]
    done={side:set() for side in ('X','Z')}
    doubled={side:set() for side in ('X','Z')}
    if checkpoint and pathlib.Path(checkpoint).exists():
        saved=json.loads(pathlib.Path(checkpoint).read_text(encoding='utf-8'))
        if saved.get('signature')!=signature or saved.get('version')!=3:
            raise ValueError('STOP: incremental checkpoint belongs to a different seed, parameter family, or solver version')
        safe=[Space(s,tuple(tuple(q) for q in sp)) for sp in saved['safe']]
        stat=collections.Counter(saved['stats'])
        for side in ('X','Z'):
            done[side]={int(x,16) for x in saved['done'][side]}
            doubled[side]={int(x,16) for x in saved['doubled'][side]}
            catalog_set=set(catalogs[side])
            if not done[side].issubset(catalog_set) or not doubled[side].issubset(catalog_set):
                raise ValueError('STOP: current root catalog omits previously processed kernel words')
        print('INCREMENTAL_RESUME processed='+str({x:len(done[x]) for x in ('X','Z')})+' safe='+str(len(safe)),file=sys.stderr,flush=True)
    def save_checkpoint():
        if checkpoint:
            atomic_checkpoint(checkpoint,{'version':3,'signature':signature,
                'done':{side:[hex(v) for v in sorted(done[side])] for side in ('X','Z')},
                'doubled':{side:[hex(v) for v in sorted(doubled[side])] for side in ('X','Z')},
                'safe':[sp.eqs for sp in safe],'stats':dict(stat)})
    if not safe:return [],dict(stat),[]
    Cs={side:row_basis(model['B'+side]) for side in ('X','Z')}
    RowRep={side:echelon_with_reps(model['B'+side],range(model['m'])) for side in ('X','Z')}
    try:
        K={side:pow2_span(dependencies(model['B'+side]),max_kernel_dim) for side in ('X','Z')}
    except RuntimeError as exc:
        # Exhaustive stabilizer-kernel union is still required by the
        # symbolic affine method. Never convert a resource cap into NO_GO.
        raise ResourceLimit('EXACT_STABILIZER_KERNEL_RESOURCE_LIMIT: '+str(exc)) from exc
    for side in ('X','Z'):
        if not safe:break
        stream=bool(getattr(catalogs[side],'ordered_unique',False)) and not checkpoint
        def ordered():
            return iter(catalogs[side]) if stream else iter(sorted(catalogs[side],key=lambda v:(v.bit_count(),v)))
        processed=0
        opp='Z' if side=='X' else 'X'
        Bbar=model['colsB'][opp]
        Tbar=model['colsT'][opp]
        Tself=model['T'+side+'0'],model['T'+side+'d']
        images=None
        # Doubled p=0 obstruction: all small ker(B_opp) words must be stabilizers.
        for a in ordered():
            if a.bit_count()>threshold//2:break
            if a in doubled[side]:continue
            if images is None:
                images=doubled_images(*Tself,K[side],Cs[side])
            stabilizer_union=doubled_loci(a,Cs[side],images,s)
            if condition_sink:condition_sink({'type':'doubled','side':side,'a':hex(a),
                'require_one_of_stabilizer_loci':[list((m,b) for _,m,b in v.eqs) for v in stabilizer_union]})
            safe=intersect_union(safe,stabilizer_union)
            stat['doubled_y']+=1
            if not stream:doubled[side].add(a)
            save_checkpoint()
            if not safe:return [],dict(stat),first_trace
        for p in ordered():
            if p in done[side]:continue
            if not safe:break
            w=p.bit_count();S=list(bit_positions(p))
            budget=(threshold-w)//2
            # R is necessarily empty when budget==0. No outside columns
            # are needed, including when threshold-w is odd.
            Sset=set(S) if budget>0 else None
            outside=[j for j in range(n) if j not in Sset] if budget>0 else ()
            # For budgets >=4, the existing exact R generator falls back to
            # combinations(outside,k). Do NOT silently run 10^12..10^18
            # combinations in a supposedly automatic construction pipeline.
            # The bound is deliberately pessimistic; hitting it means
            # INCOMPLETE, not that all coefficient directions are bad.
            if budget>=5 and max_raw_corrections is not None:
                work=sum(math.comb(len(outside),k)
                         for k in range(4,min(budget,len(outside))+1))
                if work>max_raw_corrections:
                    raise ResourceLimit(
                        f'EXACT_R_ENUMERATION_RESOURCE_LIMIT side={side} base_weight={w} '
                        f'R_budget={budget} raw_combinations={work} '
                        f'limit={max_raw_corrections}; need symbolic/MITM extension')
            p_reprow,p_outside=partial_repr(p,RowRep[side])
            in_C=(p_outside==0)
            Tbase=matvec(Tbar[0],p)
            Teffects=[matvec(t,p) for t in Tbar[1:]]
            sub_basis=echelon_with_reps([Bbar[j] for j in S],S)
            def proj(v):return partial_repr(v,sub_basis)[1]
            rembase=proj(Tbase)
            remeffects=[proj(v) for v in Teffects]
            # The quotient theorem states:
            # all y0+eta (eta in K_S) are stabilizers iff y0 is absorbed and
            # every vector of a basis of K_S is absorbed. Membership witnesses
            # k in ker(B_self^T) may differ for each eta; keep their unions
            # independent. No artificial local-kernel dimension limit.
            local_basis=local_kernel_basis(Bbar,S,sub_basis) if in_C else ()
            nulls=(0,)+local_basis if in_C else (0,)
            if in_C:
                stat['row_local_kernel_basis_vectors']+=len(local_basis)
                stat['row_local_kernel_instances']+=1
                stat['max_local_kernel_dimension']=max(
                    stat['max_local_kernel_dimension'],len(local_basis))
            extra_Rseen=set()
            # Quotient-first collision enumeration avoids naive binomial search:
            # for W6, O(n^2 + qualifying triples), rather than O(n^3).
            if budget<=0:
                # The only possible R is empty. The existing locus solver
                # below already checks whether rembase is in the span of
                # remeffects; no full-column projection or reachability
                # index is needed. Keep the same locus/condition record.
                rcols={}
                candidates=((),) if budget==0 else ()
            else:
                rcols=[proj(c) for c in Bbar]
                effect_basis=echelon_with_reps(remeffects,range(s))
                reachable=partial_repr(rembase,effect_basis)[1]
                qclasses={j:partial_repr(rcols[j],effect_basis)[1] for j in outside}
                if budget == 4:
                    from apm_four_column_corrections import four_columns
                    candidates = itertools.chain(
                        collision_supports_exact(outside, qclasses, reachable, 3),
                        four_columns(outside, qclasses, reachable, max_raw_corrections),
                    )
                else:
                    candidates = collision_supports_exact(outside, qclasses, reachable, budget)
            # For fixed p the local affine effects and each stabilizer
            # witness's voltage effects do not depend on R or eta.
            # Prepare lazily only when a feasible row-quotient locus occurs.
            row_affine=None
            # Bound extra cached vectors even if caller disables K limit.
            cache_row_affine=in_C and len(K[side])*(s+1)<=_ROW_AFFINE_MAX_VECTORS
            for tup in candidates:
                    R=0; remR=0
                    for j in tup:R|=1<<j;remR^=rcols[j]
                    if not in_C:
                        if remR in extra_Rseen:continue
                        extra_Rseen.add(remR)
                    loc=locus_for_vector(rembase,remeffects,remR,s)
                    if loc is None:continue
                    stat['projected_loci']+=1
                    if not in_C:
                        if condition_sink:condition_sink({'type':'projected_nonrow',
                            'side':side,'p':hex(p),'R':hex(R),
                            'forbidden_affine_equations':[(m,b) for _,m,b in loc.eqs]})
                        safe=subtract_space(safe,loc)
                        stat['nonrow_obstructions']+=1
                    else:
                        # It suffices to check local eta=0 and one independent
                        # basis of ker(Bbar|_S). Each eta is allowed its OWN
                        # witness r in u_p+ker(B_self^T). This avoids the
                        # incorrect quantifier swap (forall eta exists r) ->
                        # (exists r forall eta).
                        initial_y,_=partial_repr(Tbase ^ matvec(Bbar,R),sub_basis)
                        if row_affine is None:
                            effect_y=[partial_repr(v,sub_basis)[0] for v in Teffects]
                            def witness_affines():
                                for k in K[side]:
                                    r=p_reprow ^ k
                                    base_k=reduce(rowsum(Tself[0],r),Cs[side])
                                    effects_k=[reduce(a ^ rowsum(t,r),Cs[side])
                                               for a,t in zip(effect_y,Tself[1])]
                                    yield base_k,effects_k
                            if cache_row_affine:
                                row_affine=list(witness_affines())
                        for z in nulls:
                            good_for_this_y=[]
                            base_y=reduce(initial_y ^ R ^ z,Cs[side])
                            for base_k,stabilizer_effects in (row_affine if row_affine is not None else witness_affines()):
                                # Reduction by a fixed echelon basis is linear.
                                stabilizer_base=base_y ^ base_k
                                affine_stab=locus_for_vector(stabilizer_base,stabilizer_effects,0,s)
                                if affine_stab is not None:good_for_this_y.append(affine_stab)
                            if condition_sink:condition_sink({'type':'row_quotient',
                                'side':side,'p':hex(p),'R':hex(R),'local_kernel_z':hex(z),
                                'quotient_test':'particular_plus_local_kernel_basis',
                                'local_kernel_dimension':len(local_basis),
                                'zero_syndrome_locus':[(m,b) for _,m,b in loc.eqs],
                                'stabilizer_union_loci':[[(m,b) for _,m,b in v.eqs]
                                                         for v in good_for_this_y]})
                            # Keep outside loc or inside loc AND within a
                            # stabilizer locus. This is an EXACT difference.
                            safe=conditional_union(safe,loc,good_for_this_y)
                            stat['row_quotient_conditions']+=1
                            if not safe:break
                    if not safe:break
            stat['p_checked']+=1
            if not stream:done[side].add(p)
            processed+=1
            save_checkpoint()
            count_processed=processed if stream else len(done[side])
            if progress_every and count_processed%progress_every==0:
                print(f'PROGRESS side={side} processed={count_processed}/{len(catalogs[side])} '+
                      f'affine_pieces={len(safe)} conditions={stat["projected_loci"]}',file=sys.stderr,flush=True)
            if not safe:break
    save_checkpoint()
    return safe,dict(stat),first_trace


def report_for(data, mode, max_kernel_dim=12,small_n_max=22,progress_every=10,
               condition_sink=None, checkpoint=None, threshold=THRESHOLD):
    model=parse_model(data)
    if model['css_space'] is None:
        return {'status':'IMPOSSIBLE_CSS_IN_SYMBOLIC_FAMILY',
                'scope':'Specified affine family only','JLP':model['seed_config'], 'safe_affine_pieces':0}
    catalogs,independent,completeness=make_catalog(model,mode,max_n=small_n_max,threshold=threshold)
    # Deliberately omit catalog records, root progress and certification flags.
    # This permits monotone incremental constraint accumulation as roots complete.
    invariant_data={k:v for k,v in data.items() if k not in
                    ('catalog','catalog_complete','catalog_verified_by_program','catalog_provenance')}
    sig=hashlib.sha256(json.dumps({'input':invariant_data,'mode':mode,
                 'max_kernel_dim':max_kernel_dim,'threshold':threshold,'engine':'incremental_v3_local_basis'},
                 sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    safe,stats,_=analyze(model,catalogs,max_kernel_dim,progress_every,condition_sink,
                         checkpoint,sig,threshold=threshold)
    status=('IMPOSSIBLE_IN_SPECIFIED_AFFINE_FAMILY' if not safe else
            'POSSIBLE_CERTIFIED_SMALL_N' if independent else
            'POSSIBLE_VERIFIED_ROOTED_CATALOG' if model['catalog_verified_by_program'] else
            'POSSIBLE_CONDITIONAL_ON_EXTERNAL_COMPLETE_CATALOG' if model['catalog_complete'] else
            'UNDECIDED_INCOMPLETE_KERNEL_CATALOG')
    if safe and model['w13_required']:
        status='UNDECIDED_W13_NOT_ENUMERATED'
    e=safe[0].point() if safe else None
    res={'status':status,'distance_goal':f'd_X>={threshold+2} and d_Z>={threshold+2}',
         'analysis_weight_threshold':threshold,
         'local_quotient_method':'particular_plus_independent_kernel_basis',
         'method':'GF2 symbolic affine obstruction avoidance + stabilizer quotient',
         'scope':'Only defined e toggles and required linear equations; not all APM coefficients',
         's':model['s'],'base_n':model['n'],'safe_affine_pieces':len(safe),
         'candidate_direction':e,'candidate_direction_bits':list(bit_positions(e)) if e is not None else None,
         'catalog_sizes':{side:len(catalogs[side]) for side in ('X','Z')},
         'catalog_completeness':completeness,
         'w13_needed_because_column_parity_is_not_uniform_odd':model['w13_required'],
         'catalog_provenance':model.get('catalog_provenance'),
         'conditions_processed':stats,
         'symbolic_solution':[{'equations':[[m,b] for _,m,b in sp.eqs],
                                'free_dim':sp.size_log2()} for sp in safe[:128]],
         'symbolic_solution_truncated':len(safe)>128,
         'limitations':[]}
    if model['seed_config'] is not None:
        spec=model['seed_config']
        g={k:list(v) for k,v in spec['seed'].items()}
        if e is not None:
            for i in bit_positions(e):
                for label in spec['directions'][i]:
                    k=label[0];j=int(label[1:]);g[k][j]=(g[k][j]+spec['P']//2)%spec['P']
            if status.startswith('POSSIBLE_'):
                res['improved_coefficients']=g
            else:
                res['candidate_coefficients_NOT_CERTIFIED']=g
        res['JLP']={k:spec[k] for k in ('J','L','P')}
        res['seed_sha256']=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
        res['limitations'].append('Required construction conditions beyond CSS (A/B/C, cycles, rank) are not automatically complete.')
    if not independent and not model['catalog_verified_by_program'] and safe:
        res['limitations'].append(f'Positive d>={threshold+2} requires independently proven complete P/2 kernel catalogs through weight {threshold} for BOTH sides.')
    if not model['catalog_complete'] and not independent:
        res['limitations'].append('Partial catalogs may prove impossibility (negative witnesses), but cannot prove existence.')
    if model['w13_required']:
        res['limitations'].append(f'Some B columns have even parity; odd-weight logicals may exist and require an odd-weight exhaustive audit before d>={threshold+2} certification.')
    if e is not None and model['seed_config'] is not None:
        rows={}
        for side in ('X','Z'):
            b=model['B'+side]
            t=list(model['T'+side+'0'])
            for i in bit_positions(e):
                t=[a^v for a,v in zip(t,model['T'+side+'d'][i])]
            n=model['n']
            rows[side]=[(x^y)|(y<<n) for x,y in zip(b,t)]+[y|((x^y)<<n) for x,y in zip(b,t)]
        rx=len(row_basis(rows['X']));rz=len(row_basis(rows['Z']))
        pairs=set();four_cycle=False
        for r in rows['X']:
            positions=list(bit_positions(r))
            for a,b in itertools.combinations(positions,2):
                if (a,b) in pairs:four_cycle=True
                else:pairs.add((a,b))
        res['candidate_direct_matrix_checks']={
            'rank_HX':rx,'rank_HZ':rz,'k':2*model['n']-rx-rz,
            'HX_has_4_cycle':four_cycle,
            'css_from_affine_equations':True,
            'row_weights_HX':sorted(set(v.bit_count() for v in rows['X'])),
            'row_weights_HZ':sorted(set(v.bit_count() for v in rows['Z']))}
        if four_cycle:res['limitations'].append('Candidate has an H_X 4-cycle; whether it violates A/B/C depends on the exact construction definition.')
    return res


def small_example():
    # Zero check code: all lowweight logicals present, hence impossible.
    return {'n':3,'m':1,'s':2,
      'B_X_rows':[0],'B_Z_rows':[0],
      'T_X_0_rows':[0],'T_Z_0_rows':[0],
      'T_X_direction_rows':[[0],[0]],'T_Z_direction_rows':[[0],[0]]}


def selftest():
    # algebra of affine subtraction checked against point enumeration (tests only).
    for s in range(1,5):
        whole=Space(s)
        eqs=[(1<<i,0) for i in range(s)]
        one=whole.add_many(eqs)
        lhs=set()
        for sp in whole.subtract(one):
            for e in range(1<<s):
                if sp.add_many([(1<<i,(e>>i)&1) for i in range(s)]) is not None:lhs.add(e)
        assert lhs==set(range(1<<s))-{0}
        assert one.point()==0
    test=report_for(small_example(),'full',progress_every=0)
    assert test['status']=='IMPOSSIBLE_IN_SPECIFIED_AFFINE_FAMILY',test
    # Nontrivial successful positive: 2-bit CSS code with no lowweight
    # logicals is impossible at threshold12, but a full-rank stabilizer
    # CSS system has k=0 and hence no nontrivial logical (d convention>=14).
    data={'n':2,'m':2,'s':1,
      'B_X_rows':[3,0],'B_Z_rows':[0,0],
      'T_X_0_rows':[0,0],'T_Z_0_rows':[0,0],
      'T_X_direction_rows':[[0,0]],'T_Z_direction_rows':[[0,0]]}
    # Because ker Bz includes a vector not in Row Bx, a lowweight X logical exists.
    out=report_for(data,'full',progress_every=0)
    assert out['status']=='IMPOSSIBLE_IN_SPECIFIED_AFFINE_FAMILY',out
    print('SELFTEST=PASS symbolic affine elimination; full-small-n negative controls')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',type=pathlib.Path)
    p.add_argument('--output',type=pathlib.Path)
    p.add_argument('--catalog',type=pathlib.Path,help='JSON {"X":[[indices]],"Z":[[indices]]}')
    p.add_argument('--certified-catalog-dir',type=pathlib.Path,help='Re-verify ALL rooted checkpoints and import the complete catalog at requested weight')
    p.add_argument('--conditions-out',type=pathlib.Path,help='Save derived affine conditions and exact quotient conditions in JSONL')
    p.add_argument('--checkpoint',type=pathlib.Path,help='Resume symbolic constraint elimination per completed base kernel word')
    p.add_argument('--full-small-n',action='store_true',help='independently enumerate all kernel supports, n<=22')
    p.add_argument('--small-n-max',type=int,default=22)
    p.add_argument('--target-distance',type=int,choices=(10,12,14,16,18,20),default=14,
                   help='Target lower bound; exact symbolic obstruction threshold is target-2')
    p.add_argument('--max-kernel-dim',type=int,default=12)
    p.add_argument('--progress-every',type=int,default=10)
    p.add_argument('--self-test',action='store_true')
    p.add_argument('--example',action='store_true')
    a=p.parse_args()
    if a.self_test:selftest();return
    if a.example:data=small_example()
    elif a.input:data=json.loads(a.input.read_text(encoding='utf-8'))
    else:p.error('Need --input, --example, or --self-test')
    if a.catalog and a.certified_catalog_dir:
        p.error('Use --catalog OR --certified-catalog-dir, not both')
    if a.catalog:
        data['catalog']=json.loads(a.catalog.read_text(encoding='utf-8'))
    if a.certified_catalog_dir:
        import apm_kernel_catalog
        cert=apm_kernel_catalog.run(data,a.certified_catalog_dir,w=max(12,a.target_distance-2),export_only=True)
        if cert['status']!='PASS_COMPLETE_P_HALF_KERNEL_CATALOG':
            p.error(f'No complete W{max(12,a.target_distance-2)} rooted catalog: solver refuses to certify existence')
        data['catalog']=json.loads((a.certified_catalog_dir/'APM_COMPLETE_KERNEL_CATALOG.json').read_text(encoding='utf-8'))
        data['catalog_complete']=True
        data['catalog_verified_by_program']=True
        data['catalog_provenance']={'rooted_catalog_report':str(a.certified_catalog_dir/'APM_KERNEL_CATALOG_REPORT.json'),
                                    'catalog_sha256':cert['catalog_sha256']}
    sink=None; fout=None
    if a.conditions_out:
        a.conditions_out.parent.mkdir(parents=True,exist_ok=True)
        fout=a.conditions_out.open('a' if a.checkpoint and a.checkpoint.is_file() else 'w',encoding='utf-8')
        def sink(obj):
            fout.write(json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\n')
    try:
        result=report_for(data,'full' if a.full_small_n else 'given',a.max_kernel_dim,a.small_n_max,a.progress_every,sink,a.checkpoint,threshold=a.target_distance-2)
    finally:
        if fout:fout.close()
    if a.conditions_out:
        result['derived_conditions_jsonl']=str(a.conditions_out)
    txt=json.dumps(result,ensure_ascii=False,indent=2)
    if a.output:
        a.output.parent.mkdir(parents=True,exist_ok=True)
        a.output.write_text(txt+'\n',encoding='utf-8')
    print(txt)

if __name__=='__main__':main()
