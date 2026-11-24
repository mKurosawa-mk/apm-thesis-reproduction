#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V5: fresh, checksum-verified W10/W12 base supports from W<=12 root circuits.

A finished root enumerates *all* minimal zero-syndrome supports with that
minimum column. An incomplete root has no completeness implications. Every
reported support is checked against the current B_opp, and the W<=8 catalog is
independently loaded from the current seed's V2--V4 stages. W10/W12 are then
composed as disjoint unions of known circuits. Full W10/W12 coverage is claimed
ONLY after all X/Z roots finish, with no resource cap on composition reached.
Partial supports may be used ONLY to certify negative obstructions.
"""
from __future__ import annotations
import collections, gzip, hashlib, json, os, pathlib, tempfile
import apm_d14_condition_solver as S
import apm_kernel_catalog as K
import apm_physical_w8 as PH

VERSION='APM_FRESH_BASE_W10_W12_V5_20261103'

class ResourceLimit(RuntimeError):
    pass


def verified_lower(g,P,model,out):
    lower={'X':set(),'Z':set()}; hashes={}
    for filename,weights in [
        ('algebraic_w2w4_report.json',(2,4)),
        ('algebraic_w6_report.json',(6,)),
        ('algebraic_w8_report.json',(8,))]:
        part,sha=PH._load_archive(out,filename,weights,g,P,model)
        hashes[filename]=sha
        for side in ('X','Z'):
            new=set(part[side])
            if lower[side] & new:raise ValueError('Overlapping lower-weight support archives')
            lower[side]|=new
    return lower,hashes


def collect_roots(model,out,*,max_progress_circuits=2000):
    """Always reverify rooted data against the newly reconstructed matrix."""
    case=K.cases_for_model(model)
    n=model['n']; counts={}; circuits={};progress_stats={}
    for side in ('X','Z'):
        words=set();done=0; hist=collections.Counter();partial_count=0;partial_roots=0
        for root in range(n):
            p=K.rooted_path(out,side,root)
            if p.exists():
                item=K.verify_entry(p,side,root,case[side],12)
                done+=1
                seqs=item['supports']
            else:
                cp=K.progress_path(out,side,root)
                if not cp.exists() or max_progress_circuits==0:continue
                state=K.verified_progress(cp,side,root,case[side],12)
                partial_roots+=1
                # Use an explicitly bounded prefix of signed progress witnesses.
                remaining=max(0,max_progress_circuits-partial_count)
                seqs=state['found'][:remaining]
                partial_count+=len(seqs)
            for seq in seqs:
                if not (0<len(seq)<=12 and seq==sorted(set(seq)) and seq[0]==root
                        and all(isinstance(j,int) and 0<=j<n for j in seq)
                        and S.matvec(case[side]['cols'],sum(1<<j for j in seq))==0
                        and len(S.row_basis(case[side]['cols'][j] for j in seq[:-1]))==len(seq)-1):
                    raise ValueError('Invalid incomplete W12 progress witness')
                word=sum(1<<j for j in seq)
                if word in words:raise ValueError('Repeated base circuit across roots')
                words.add(word);hist[len(seq)]+=1
        counts[side]=done
        circuits[side]=words
        progress_stats[side]={'partial_root_checkpoints':partial_roots,'verified_progress_circuits_used':partial_count}
    return counts,circuits,progress_stats


def compose_with_limit(circuits,*,max_words=250000,max_joins=4000000):
    """Construct all words known from circuit decomposition, bounded safely.

    The same function is used for testing completeness on small brute-force
    models. If it hits any cap, it *raises* and cannot certify absence.
    """
    if any(v<=0 or v.bit_count()>12 for v in circuits):
        raise ValueError('Invalid circuit')
    seeds=sorted(set(circuits),key=lambda v:(v.bit_count(),v))
    known=set(seeds);frontier=seeds
    if max_words and len(known)>max_words:raise ResourceLimit('Too many initial circuits')
    joins=0
    while frontier:
        new=[]
        for u in frontier:
            for v in seeds:
                # valid support decomposition must be a DISJOINT union
                if u.bit_count()+v.bit_count()>12:break
                joins+=1
                if max_joins and joins>max_joins:
                    raise ResourceLimit('Disjoint-union composition budget exhausted')
                if u&v:continue
                union=u|v
                if union not in known:
                    known.add(union);new.append(union)
                    if max_words and len(known)>max_words:
                        raise ResourceLimit('Composed support count exceeds bound')
        frontier=new
    return known,joins


def archive_atomic(path,doc):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('wb',delete=False,dir=path.parent,prefix='.apm-w12-') as f:
        temp=pathlib.Path(f.name)
        with gzip.GzipFile(fileobj=f,mode='wb',compresslevel=6) as z:
            z.write(json.dumps(doc,sort_keys=True,separators=(',',':')).encode('utf8'))
    os.replace(temp,path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compile_report(g,P,model,out,*,max_words=250000,max_joins=4000000,
                   max_progress_circuits=2000):
    out=pathlib.Path(out)
    if model.get('w13_required'):
        raise ValueError('Odd-column parity required for even-only W2-W12 catalog; completeness unproven')
    lower,hashes=verified_lower(g,P,model,out)
    root_counts,circuits,progress_stats=collect_roots(model,out/'base_kernel',max_progress_circuits=max_progress_circuits)
    complete=all(root_counts[x]==model['n'] for x in ('X','Z'))
    all_words={}; records={}
    for side in ('X','Z'):
        opp='Z' if side=='X' else 'X'
        # Every known <=8 circuit must occur among independent lower catalogs.
        unknown_low={v for v in circuits[side] if v.bit_count()<=8}-lower[side]
        if unknown_low:raise ValueError('W12 rooted circuits contradict W<=8 coefficient-derived catalogs')
        # All provided W<=8 words are valid; appending them permits early
        # obstructions even while no W12 root has completed.
        combined=set(lower[side])|set(circuits[side])
        words,joins=compose_with_limit(combined,max_words=max_words,max_joins=max_joins)
        if any(S.matvec(model['colsB'][opp],v) for v in words):
            raise ValueError('Nonzero syndrome in composed W<=12 base word')
        # If full, additionally check exact agreement with the lower catalog.
        if complete and {v for v in words if v.bit_count()<=8}!=lower[side]:
            raise ValueError('Complete rooted W12 contradicts W<=8 algebraic catalog')
        records[side]={
            'roots_verified':root_counts[side],
            'roots_expected':model['n'],
            'total_kernel_supports_le12':len(words),
            'W10_count':sum(v.bit_count()==10 for v in words),
            'W12_count':sum(v.bit_count()==12 for v in words),
            'circuit_W10_count':sum(v.bit_count()==10 for v in circuits[side]),
            'circuit_W12_count':sum(v.bit_count()==12 for v in circuits[side]),
            'join_cases':joins,
            **progress_stats[side],
        }
        all_words[side]=sorted(words,key=lambda v:(v.bit_count(),v))
    archive=out/'algebraic_w10w12_supports.json.gz'
    doc={'version':VERSION,'P':P,'base_modulus':P//2,
         'seed_sha256':K.packed_sha(g),
         'complete_both_sides':complete,'root_counts':root_counts,
         'supports':{side:[list(S.bit_positions(v)) for v in all_words[side]]
                     for side in ('X','Z')}}
    sha=archive_atomic(archive,doc)
    report={'generator':VERSION,
            'status':'COMPLETE_BASE_W2_TO_W12' if complete else 'PARTIAL_VALID_BASE_SUPPORTS_NEGATIVE_ONLY',
            'basis_catalog_complete_through_weight':12 if complete else 8,
            'root_counts':root_counts,'roots_expected_per_side':model['n'],
            'progress_circuit_cap_per_side':max_progress_circuits,
            'records':records,'support_archive':archive.name,
            'support_archive_sha256':sha,'seed_sha256':K.packed_sha(g),
            'W2W4W6W8_source_sha256':hashes,
            'proof_scope':'Base modulus P/2: exact full W2-W12 only if both sides all roots complete',
            'limitations':['Incomplete roots never certify missing W10 or W12 words.',
                          'Base supports alone do not prove physical d>=14.',
                          'Only current input seed freshly computed; no historic support data reused.']}
    K.atomic_json(out/'algebraic_w10w12_report.json',report)
    return report,all_words


def load_checked(g,P,model,out):
    """For auditing/condition generation: reject wrong seed, tampering, or stale roots."""
    out=pathlib.Path(out)
    report=json.loads((out/'algebraic_w10w12_report.json').read_text(encoding='utf8'))
    if report['seed_sha256']!=K.packed_sha(g):raise ValueError('W12 report seed mismatch')
    archive=out/report['support_archive']
    if pathlib.Path(report['support_archive']).name!=report['support_archive']:
        raise ValueError('Invalid archive name')
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=report['support_archive_sha256']:
        raise ValueError('W12 archive digest mismatch')
    with gzip.open(archive,'rt',encoding='utf8') as f:doc=json.load(f)
    if doc['P']!=P or doc['seed_sha256']!=K.packed_sha(g):
        raise ValueError('W12 support seed/P mismatch')
    counts,roots,progress_stats=collect_roots(model,out/'base_kernel',max_progress_circuits=report['progress_circuit_cap_per_side'])
    if counts!=report['root_counts'] or counts!=doc['root_counts']:
        raise ValueError('W12 rooted record count mismatch')
    if (report['basis_catalog_complete_through_weight']==12) != bool(doc['complete_both_sides']):
        raise ValueError('W12 completeness assertion mismatch')
    lower,hashes=verified_lower(g,P,model,out)
    if hashes!=report['W2W4W6W8_source_sha256']:
        raise ValueError('W12 lower archive provenance changed')
    words={}
    for side in ('X','Z'):
        opp='Z' if side=='X' else 'X'
        values=doc['supports'][side]
        bits=[]
        for seq in values:
            if not seq or seq!=sorted(set(seq)) or not all(isinstance(j,int) and 0<=j<model['n'] for j in seq):
                raise ValueError('Invalid W12 support format')
            v=sum(1<<j for j in seq)
            if v.bit_count()>12 or S.matvec(model['colsB'][opp],v):
                raise ValueError('Invalid W12 support weight/syndrome')
            bits.append(v)
        if len(bits)!=len(set(bits)) or not set(lower[side]).issubset(bits):
            raise ValueError('W12 support archive has duplicates/missing lower supports')
        if not roots[side].issubset(bits):
            raise ValueError('W12 archive missing completed rooted circuits')
        words[side]=bits
    return report,words
