"""Independent physical-matrix verifier for a universal doubled obstruction.

For P=2h divisible by four, h*h=0 modulo P. An odd multiplier remains a
unit after adding h and (a+h)^-1=a^-1-h*a^-2. Each changed edge therefore
only XORs its sheet bit, affinely in the independent coefficient toggles.
"""
import hashlib
import json

from verify_C_independent import column_builder, echelon_basis


SCHEMA = 'APM_FULL_HALF_DOUBLED_SEPARATOR_V1'
REASON = 'VERIFIED_PARTIAL_DOUBLED_OBSTRUCTION'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':'),
                                     ensure_ascii=False).encode()).hexdigest()


def indices(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length()-1
        mask ^= bit


def dependencies(rows):
    pivots, kernel = {}, []
    for i,row in enumerate(rows):
        combination = 1<<i
        while row:
            pivot = row.bit_length()-1
            if pivot not in pivots:
                pivots[pivot] = row,combination
                break
            value, source = pivots[pivot]
            row ^= value
            combination ^= source
        else:
            kernel.append(combination)
    require(len(pivots)+len(kernel)==len(rows),'Inconsistent projection dependencies')
    return kernel


def sheets(seed, P, side):
    h = P//2
    rows = [[0,0] for _ in range(3*P)]
    for col, checks in enumerate(column_builder(seed,P,side)):
        block, coordinate = divmod(col,P)
        value = 1<<(block*h+coordinate%h)
        for index in indices(checks):
            rows[index][coordinate//h] |= value
    B, T = [], []
    for group in range(3):
        for y in range(h):
            lo, hi = rows[group*P+y],rows[group*P+y+h]
            require(lo==hi[::-1],'Physical half-period pairing failed')
            B.append(lo[0]^lo[1])
            T.append(lo[1])
    return B,T


def parity(v):
    return v.bit_count() & 1


def verify(data, cert):
    P = data['P']
    require(cert.get('schema')==SCHEMA and cert.get('normalized_seed_sha256')==digest(data),
            'Certificate schema or normalized input digest differs')
    require(type(P) is int and P>=4 and P%4==0 and (data['J'],data['L'])==(3,12)
            and data['modification_family']=='full_half',
            'Proof scope requires J=3 L=12 and full_half with P divisible by four')
    require(cert.get('P')==P and cert.get('target_distance')==data['target_distance']
            and cert.get('family')=='full_half','Certificate parameter scope differs')
    h,seed,side = P//2,data['seed'],cert['side']
    require(side in ('X','Z'),'Invalid witness side')
    support = cert['support']
    require(isinstance(support,list) and support and all(type(j) is int and 0<=j<12*h for j in support)
            and support==sorted(set(support)) and 2*len(support)<data['target_distance'],
            'Invalid support or physical witness weight')
    word = sum(1<<j for j in support)
    sep = int(cert['separator'],16)
    require(0<sep<1<<(12*h) and parity(sep&word)==1,'Separator does not detect the witness')
    B,T = sheets(seed,P,side)
    other,_ = sheets(seed,P,'Z' if side=='X' else 'X')
    require(not any(parity(row&word) for row in other),'Doubled support has nonzero syndrome')
    require(not any(parity(row&sep) for row in B),'Separator fails on projected row space')
    kernel = dependencies(B)

    def check(rows):
        pairing = sum(parity(row&sep)<<i for i,row in enumerate(rows))
        require(not any(parity(k&pairing) for k in kernel),'Separator fails on lift dependency')

    # It suffices to annihilate T_e on dependencies at zero and the 24 unit
    # changes. Each scalar parity is affine, hence vanishes on the whole family.
    check(T)
    for kind in 'abcd':
        for i in range(6):
            changed = {name:list(values) for name,values in seed.items()}
            changed[kind][i] = (changed[kind][i]+h)%P
            base,lift = sheets(changed,P,side)
            require(base==B,'Toggle changed the half-period projection')
            check(lift)
    return {'status':'PASS_INDEPENDENT_DOUBLED_OBSTRUCTION','side':side,
            'normalized_seed_sha256':digest(data),'physical_weight':2*len(support),
            'checked_dependency_dimension':len(kernel),'projected_rank':len(echelon_basis(B)),
            'affine_family_dimension':24,'catalog_complete':False,'positive_certificate':False}


def main():
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--certificate',type=Path,required=True)
    args = parser.parse_args()
    try:
        data = json.loads(args.input.read_text(encoding='utf-8-sig'))
        cert = json.loads(args.certificate.read_text(encoding='utf-8-sig'))
        result = verify(data,cert)
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        print(json.dumps({'status':'NOT_VERIFIED','reason':str(exc)}))
        return 2
    print(json.dumps(result,indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
