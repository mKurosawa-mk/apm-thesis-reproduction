#!/usr/bin/env python3
"""Independent finite-model checks for the double-cover quotient theorem.

This is NOT an exhaustive test for P=384 or an existence proof for d>=20.
It independently enumerates all 2n-bit words for small CSS double covers
and compares against the (p,y), absorption-space, and (p,R) formulations.
"""
import random


def bits(v):
    while v:
        a=v & -v
        yield a.bit_length()-1
        v ^= a


def mat(rows, x):
    return sum(((v & x).bit_count() & 1) << i for i, v in enumerate(rows))


def transpose(rows, v):
    a=0
    for i in bits(v):
        a ^= rows[i]
    return a


def span(rows):
    s={0}
    for r in rows:
        s |= {x ^ r for x in list(s)}
    return s


def ranks(rows):
    return (len(span(rows))).bit_length()-1


def sample_model(rng, n, m):
    while True:
        BX=[rng.randrange(1<<n) for _ in range(m)]
        orth=[v for v in range(1<<n) if mat(BX,v)==0]
        BZ=[rng.choice(orth) for _ in range(m)]
        if ranks(BX)>=1 and ranks(BZ)>=1:
            break
    def tpair():
        while True:
            TX=[rng.randrange(1<<n) for _ in range(m)]
            TZ=[]
            for j in range(m):
                desired=sum(((TX[i] & BZ[j]).bit_count()&1)<<i for i in range(m))
                choices=[v for v in range(1<<n) if mat(BX,v)==desired]
                if not choices:break
                TZ.append(rng.choice(choices))
            if len(TZ)==m:return TX,TZ
    ts=[tpair() for _ in range(3)]
    return BX,BZ,ts


def Hrows(B,T,n):
    return [(b^t)|(t<<n) for b,t in zip(B,T)] + [t|((b^t)<<n) for b,t in zip(B,T)]


def test():
    rng=random.Random(8101820)
    number_of_models=70
    checked_cases=0
    checked_vectors=0
    for trial in range(number_of_models):
        n,m=5,2
        BX,BZ,ts=sample_model(rng,n,m)
        for z in range(4):
            TX=list(ts[0][0]);TZ=list(ts[0][1])
            for d in range(2):
                if (z>>d)&1:
                    TX=[x^a for x,a in zip(TX,ts[d+1][0])]
                    TZ=[x^a for x,a in zip(TZ,ts[d+1][1])]
            HX,HZ=Hrows(BX,TX,n),Hrows(BZ,TZ,n)
            assert all(mat(HZ,r)==0 for r in HX),'CSS missing'
            for Bself,Tself,Bopp,Topp,Hself,Hopp in ((BX,TX,BZ,TZ,HX,HZ),(BZ,TZ,BX,TX,HZ,HX)):
                C=span(Bself)
                K=[r for r in range(1<<m) if transpose(Bself,r)==0]
                A=span(list(C)+[transpose(Tself,k) for k in K])
                kernB={p for p in range(1<<n) if mat(Bopp,p)==0}
                assert A<=kernB,'Absorption must be within opposite base kernel'
                Pz={p for p in kernB if mat(Topp,p) in {mat(Bopp,y) for y in range(1<<n)}}
                assert C<=Pz
                kerphys={x for x in range(1<<(2*n)) if mat(Hopp,x)==0}
                stab=span(Hself)
                assert stab<=kerphys
                assert len(kerphys)//len(stab)==(len(kernB)//len(A))*(len(Pz)//len(C)), 'exact sequence dimension'
                projected=set()
                for x in range(1<<(2*n)):
                    x0=x & ((1<<n)-1); y=x>>n; p=x0^y
                    kernel_rule = p in kernB and mat(Bopp,y)==mat(Topp,p)
                    assert (x in kerphys)==kernel_rule
                    if x not in kerphys:continue
                    projected.add(p)
                    if p in C:
                        representatives=[r for r in range(1<<m) if transpose(Bself,r)==p]
                        assert representatives
                        quotient_rule = (y ^ transpose(Tself,representatives[0])) in A
                        assert (x in stab)==quotient_rule, 'stabilizer quotient mismatch'
                    else:
                        assert x not in stab
                    checked_vectors+=1
                assert projected==Pz
                # Direct small-n W-safety vs the exact (p,R,local y_S) condition.
                for W in range(0,2*n+1,2):
                    direct=any(x.bit_count()<=W and x not in stab for x in kerphys)
                    projected_obstruction=False
                    for p in kernB:
                        if p.bit_count()>W:continue
                        S=[i for i in range(n) if (p>>i)&1]
                        outside=[i for i in range(n) if not (p>>i)&1]
                        for R in range(1<<len(outside)):
                            if p.bit_count()+2*R.bit_count()>W:continue
                            rmask=sum(1<<outside[i] for i in bits(R))
                            for local in range(1<<len(S)):
                                y=rmask^sum(1<<S[i] for i in bits(local))
                                if mat(Bopp,y)!=mat(Topp,p):continue
                                if p not in C:
                                    projected_obstruction=True
                                else:
                                    rep=next(r for r in range(1<<m) if transpose(Bself,r)==p)
                                    if (y^transpose(Tself,rep)) not in A:
                                        projected_obstruction=True
                                if projected_obstruction:break
                            if projected_obstruction:break
                        if projected_obstruction:break
                    assert direct==projected_obstruction, (trial,z,W)
                    checked_cases+=1
    print(f'PASS_DOUBLE_COVER_THEOREMS: {number_of_models} random CSS base models x 4 directions x 2 sides; '
          f'{checked_cases} exact weight-threshold comparisons; {checked_vectors} physical kernel words checked; '
          'quotient exact-sequence, affine CSS, support/weight, and membership agree')

if __name__=='__main__':test()
