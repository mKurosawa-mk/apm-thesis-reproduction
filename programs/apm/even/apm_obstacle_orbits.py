"""Exact obstacle orbit reduction for J=3,L=12 half-period APM families.
A common physical column translation, with row translations on both H sides,
is certified for every ambient mask (not merely for the base matrix).
No catalog is imported from another run.
"""
import hashlib
import math

VERSION = 'COMMON_PHYSICAL_TRANSLATION_V11'


def slopes(g, P, side):
    return [[(g['a' if b < 6 else 'c'][(b % 6-r) % 6]
              if side == 'X' else
              pow(g['c' if b < 6 else 'a'][(r-b % 6) % 6], -1, P))
             for b in range(12)] for r in range(3)]


def translation(config):
    P = int(config['P']); h = P//2
    if P < 4 or P % 2 or (int(config['J']), int(config['L'])) != (3,12):
        raise ValueError('Unsupported half-period APM scope')
    g = config['seed']; dirs = config['directions']
    if P%4 and any(tag[0] in 'ac' for group in dirs for tag in group):
        raise ValueError('Odd half modulus requires fixed unit slopes')
    # For translation-only toggles the slopes are fixed. Otherwise,
    # All unit slopes remain units under adding h. Since h^2=0 (mod P),
    # both slopes and inverse slopes are affine sums of their unit-mask
    # changes modulo P, including overlapping toggle groups.
    base = {side: slopes(g,P,side) for side in 'XZ'}
    a = base['X'][0]
    ratios = [a[0]*pow(x,-1,P)%P for x in a]
    variants = [g]
    for group in dirs:
        gg = {k:list(g[k]) for k in 'abcd'}
        for label in group:
            k,i = label[0],int(label[1:]); gg[k][i]=(gg[k][i]+h)%P
        variants.append(gg)
    period = 1
    for gg in variants:
        for side in 'XZ':
            for r, ar in enumerate(slopes(gg,P,side)):
                for b,alpha in enumerate(ar):
                    diff = alpha*ratios[b]-base[side][r][0]
                    period=math.lcm(period,P//math.gcd(P,diff))
    shifts=[period*x%P for x in ratios]
    rows={side:[period*ar[0]%P for ar in base[side]] for side in 'XZ'}
    return dict(version=VERSION,physical_period=period,physical_order=P//period,
                projected_order=h//math.gcd(h,period),column_shifts=shifts,row_shifts=rows)


def move(v,h,shifts):
    # Rotate each h-coordinate block of the projected support.
    mask=(1<<h)-1; out=0
    for b,d in enumerate(shifts):
        x=(v>>(b*h))&mask; d%=h
        out |= (((x<<d)|(x>>(h-d)))&mask)<<(b*h)
    return out


def representative_digest(values):
    digest=hashlib.sha256()
    for v in values:digest.update(f'{v:x}\n'.encode('ascii'))
    return digest.hexdigest()


def representatives(catalog, config, threshold):
    cert=translation(config); h=config['P']//2
    counts={}; reps={}
    for side in 'XZ':
        values=catalog[side]; remaining=set(values)
        if len(remaining)!=len(values):raise ValueError('Duplicate kernel support')
        if cert['projected_order']==1:
            rep=list(values)
        else:
            rep=[]
            while remaining:
                p=remaining.pop(); orbit={p}; q=move(p,h,cert['column_shifts'])
                while q!=p:
                    if q in orbit or len(orbit)>=cert['projected_order']:
                        raise ValueError('Invalid projected orbit order')
                    if q not in remaining:
                        raise ValueError('Full base catalog not closed under physical translation')
                    remaining.remove(q); orbit.add(q); q=move(q,h,cert['column_shifts'])
                rep.append(min(orbit))
        reps[side]=sorted(rep,key=lambda x:(x.bit_count(),x))
        counts[side]={'full':len(values),'representatives':len(rep),
                      'doubled_full':sum(v.bit_count()<=threshold//2 for v in values),
                      'doubled_representatives':sum(v.bit_count()<=threshold//2 for v in rep)}
    cert['counts']=counts
    cert['representative_sha256']={side:representative_digest(reps[side]) for side in 'XZ'}
    return reps,cert
