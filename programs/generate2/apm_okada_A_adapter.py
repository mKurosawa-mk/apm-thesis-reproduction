#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Proof-checked Okada-style Stage-A backend for the original generate pipeline.

This module replaces ONLY the base-kernel catalog generator used by the
legacy DABC pipeline. It produces apm_kernel_catalog's EXACT w=12 output
interface. A rooted search is accepted only after independent proof-tree
replay; canonical orbit reduction is separately verified from source edges.

Requires g++ with C++20. Hard row limit in the included verifier: 576 (P<=384).
"""
from __future__ import annotations
import concurrent.futures
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

import apm_kernel_catalog as K
import apm_d14_condition_solver as S
import apm_orbit_catalog as O

HERE=Path(__file__).resolve().parent
GEN_SRC=HERE/'okada_proof_generator.cpp'
CHECK_SRC=HERE/'okada_proof_checker.cpp'
MAX_CHECK_ROWS=576
VERSION='APM_GENERATE_STAGE_A_OKADA_COMPAT_V1'


def sha(path:Path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def binaries(out:Path):
    dest=out/'okada_proofs'/'bin';dest.mkdir(parents=True,exist_ok=True)
    suffix='.exe' if os.name=='nt' else ''
    res=[]
    for src,name in [(GEN_SRC,'generator'),(CHECK_SRC,'checker')]:
        exe=dest/(name+suffix)
        signature=dest/(name+'.source.sha256')
        current=sha(src)
        if not exe.is_file() or not signature.is_file() or signature.read_text().strip()!=current:
            tmp=dest/(name+'.compile'+suffix)
            p=subprocess.run(['g++','-O3','-std=c++20',str(src),'-o',str(tmp)],capture_output=True,text=True)
            if p.returncode:raise RuntimeError(f'Cannot compile {src.name}: {p.stderr[-1600:]}')
            tmp.replace(exe);signature.write_text(current+'\n')
        res.append(exe)
    return tuple(res)


def make_graph(case,sym,side,out):
    h=sym['h'];n=len(case['cols']);m=3*h
    if m>MAX_CHECK_ROWS:
        raise ValueError(f'OKADA_A_UNSUPPORTED_P: 3*(P/2)={m} exceeds checker limit {MAX_CHECK_ROWS}; choose legacy engine explicitly')
    if n!=sym['L']*h:raise ValueError('Unexpected base graph dimensions')
    roots=[b*h+j for b in range(sym['L']) for j in range(sym['period'])]
    lines=[f'{n} {m} {len(roots)}']
    for col in case['cols']:
        entry=[]
        for g in range(3):
            part=col>>(g*h)&((1<<h)-1)
            if part.bit_count()!=1:raise ValueError('Invalid column: each colour must have exactly one neighbour')
            entry.append(g*h+part.bit_length()-1)
        lines.append(' '.join(map(str,entry)))
    lines.extend(map(str,roots))
    content='\n'.join(lines)+'\n'
    graph=out/'okada_proofs'/f'graph_{side}.txt';graph.parent.mkdir(parents=True,exist_ok=True)
    # Bind the proof to EXACT bytes.  Path.write_text() in Windows text mode
    # converts LF -> CRLF while the digest below hashes LF, causing the
    # second make_graph() call (proof replay) to reject an unchanged graph.
    expected=content.encode('ascii')
    digest=hashlib.sha256(expected).hexdigest()
    if graph.is_file():
        actual=graph.read_bytes()
        if actual!=expected:
            # Repair ONLY a newline-equivalent graph created by the old
            # Windows text-mode writer.  Any semantic change remains fatal.
            if actual.replace(b'\r\n',b'\n')!=expected:
                raise ValueError('Base graph changed in existing run folder; use new output directory')
            tmp=graph.with_name(graph.name+'.lf-repair.tmp')
            try:
                tmp.write_bytes(expected)
                os.replace(tmp,graph)
            finally:
                tmp.unlink(missing_ok=True)
    else:
        # Binary write avoids platform newline translation permanently.
        graph.write_bytes(expected)
    if sha(graph)!=digest:
        raise ValueError(f'Base graph bytes mismatch after canonicalization: {side}')
    return graph,digest,roots


def paths(out,side,root):
    prefix=out/'okada_proofs'/side
    return prefix/f'r{root:05d}.trace.gz',K.rooted_path(out,side,root)


def replay(graph,rootidx,w,trace_gz,checker,max_nodes=10_000_000_000):
    with tempfile.TemporaryDirectory(prefix='okada_A_replay_') as d:
        raw=Path(d)/'trace.bin'
        with gzip.open(trace_gz,'rb') as r,raw.open('wb') as f:
            shutil.copyfileobj(r,f,1<<20)
        p=subprocess.run([str(checker),str(graph),str(raw),str(rootidx),str(w),str(max_nodes)],
                         capture_output=True,text=True)
        if p.returncode:
            raise ValueError(f'Independent proof verifier rejected {trace_gz}: {p.stderr[-400:]}')
        result=json.loads(p.stdout)
        if result.get('status')!='VERIFIED_COMPLETE_ROOT':raise ValueError('Proof verifier did not certify full root')
        return result


def verify_canonical(out,side,root,idx,case,graph,graph_hash,checker,w=12):
    trace,docpath=paths(out,side,root)
    if not docpath.is_file() or not trace.is_file():return None
    doc=K.verify_entry(docpath,side,root,case,w)
    proof=doc.get('okada_proof')
    if not proof:
        raise ValueError(f'Foreign legacy A root {side}:{root} is not proof-certified: select a NEW --out directory')
    if proof.get('graph_sha256')!=graph_hash or proof.get('trace_sha256')!=sha(trace) or proof.get('root_index')!=idx:
        raise ValueError(f'Wrong certificate hashes/index for {side}:{root}')
    # The independent current checker replays the entire complete tree.
    # Updating the *generator* does not invalidate older verified proofs.
    # The stored hashes remain bound to the immutable root JSON's self hash.
    if not proof.get('generator_source_sha256') or not proof.get('checker_source_sha256'):
        raise ValueError(f'Missing proof implementation provenance at {side}:{root}')
    checked=replay(graph,idx,w,trace,checker,max_nodes=max(10_000_000_000,int(doc['nodes'])+2))
    if checked['root']!=root or checked['W']!=w:
        raise ValueError(f'Proof root mismatch: {side}:{root}')
    supps=sorted({tuple(s) for s in checked['hits']})
    stored=sorted({tuple(s) for s in doc['supports']})
    if supps!=stored or len(stored)!=len(doc['supports']):
        raise ValueError(f'Proof and legacy catalog disagree at {side}:{root}')
    return doc


def one_root(job):
    (side,idx,root,w,out,graph,graph_hash,case,gen,checker,node_limit,seconds_limit)=job
    out=Path(out);graph=Path(graph)
    existing=verify_canonical(out,side,root,idx,case,graph,graph_hash,checker,w)
    if existing is not None:return side,root,'CACHED_PROOF_VERIFIED',existing['nodes'],0,existing['nodes']
    trace,docpath=paths(out,side,root)
    if docpath.exists():
        raise ValueError(f'Unproven A root must not be used: {side}:{root}')
    trace.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='okada_A_generate_') as d:
        partial_prefix=out/'okada_proofs'/side/f'r{root:05d}.partial'
        raw=Path(str(partial_prefix)+'.trace.bin')
        state=Path(str(partial_prefix)+'.state')
        limit=max(1,int(node_limit)) if node_limit else 9_000_000_000_000_000
        sec=max(.01,float(seconds_limit)) if seconds_limit else 1_000_000_000.0
        command=[str(gen),str(graph),str(w),str(idx),'1',str(limit),str(sec),'combined',
                 f'--proof={raw}',f'--checkpoint={state}',
                 f'--graph-sha256={graph_hash}',f'--engine-sha256={sha(GEN_SRC)}',
                 '--checkpoint-every=1000000']
        proc=subprocess.run(command,capture_output=True,text=True)
        if proc.returncode not in (0,3):
            raise RuntimeError(f'Okada generator error {side}:{root}: {proc.stderr[-350:]}')
        if not proc.stdout.strip():return side,root,'INCOMPLETE_NO_OUTPUT',0
        obj=json.loads(proc.stdout.strip().splitlines()[-1])
        if obj.get('root_index')!=idx or obj.get('root')!=root or obj.get('W')!=w:
            raise ValueError('Generator produced wrong root/W')
        if obj.get('status')!='COMPLETE_ROOT' or proc.returncode!=0:
            return side,root,'INCOMPLETE_RESUMABLE',obj.get('nodes',0),obj.get('nodes_this_run',0),obj.get('resumed_from_nodes',0)
        checked=subprocess.run([str(checker),str(graph),str(raw),str(idx),str(w),str(max(obj['nodes']+2,2))],
                               capture_output=True,text=True)
        if checked.returncode:raise RuntimeError(f'Independent checker rejects {side}:{root}: {checked.stderr[-350:]}')
        chk=json.loads(checked.stdout)
        if (chk['root'],chk['W'],chk['nodes'])!=(root,w,obj['nodes']):
            raise ValueError('Checker does not match generator root W nodes')
        supports=sorted({tuple(s) for s in chk['hits']},key=lambda s:(len(s),s))
        # Resume mode never trusts or persists the generator's partial hits.
        # The independent checker reconstructs all circuits from the entire proof.
        if 'hits' in obj and sorted({tuple(s) for s in obj['hits']})!=sorted(supports):
            raise ValueError('Generator/checker hit mismatch')
        if len(supports)!=chk['circuits']:raise ValueError('Duplicate circuits in proof')
        # Save trace and legacy interface atomically; every future reuse replays the tree.
        gztemp=Path(d)/'trace.gz'
        with raw.open('rb') as f,gzip.open(gztemp,'wb',compresslevel=1) as z:
            shutil.copyfileobj(f,z,1<<20)
        trace_tmp=trace.with_suffix('.gz.new')
        shutil.copy2(gztemp,trace_tmp);trace_tmp.replace(trace)
        doc={'complete':True,'nodes':obj['nodes'],'nodes_total':obj['nodes'],
             'seconds':obj.get('seconds',0.0),'supports':[list(s) for s in supports],
             'side':side,'root':root,'w':w,'version':K.VERSION,'domain_sha256':case['hash'],
             'okada_proof':{'version':VERSION,'trace_sha256':sha(trace),
                 'graph_sha256':graph_hash,'root_index':idx,
                 'generator_source_sha256':sha(GEN_SRC),'checker_source_sha256':sha(CHECK_SRC)}}
        doc['self_sha256']=K.packed_sha(doc)
        K.atomic_json(docpath,doc)
        K.verify_entry(docpath,side,root,case,w)
        # Only now is this root certified. Drop the untrusted partial cursor.
        state.unlink(missing_ok=True)
        raw.unlink(missing_ok=True)
        return side,root,'PROOF_VERIFIED',obj['nodes'],obj.get('nodes_this_run',obj['nodes']),obj.get('resumed_from_nodes',0)


def verify_proof_package(data,out,*,only_completed=False,workers=4,w=12):
    """Replay all available *canonical* root certificates, never trust labels alone."""
    out=Path(out);model=S.parse_model(data);cases=K.cases_for_model(model)
    sym=O.certified_translation(model,cases)
    gen,checker=binaries(out)
    roots=[b*sym['h']+i for b in range(sym['L']) for i in range(sym['period'])]
    cases_map={side:make_graph(cases[side],sym,side,out) for side in 'XZ'}
    jobs=[];missing={'X':[],'Z':[]}
    for side in 'XZ':
        graph,digest,roots2=cases_map[side]
        assert roots2==roots
        for idx,root in enumerate(roots):
            trace,entry=paths(out,side,root)
            if not trace.is_file() or not entry.is_file():
                missing[side].append(root)
            else:
                jobs.append((side,root,idx,cases[side],graph,digest))
    # Verification is I/O and subprocess bound, so threads are fine.
    def task(a):
        side,root,idx,case,graph,gs=a
        return verify_canonical(out,side,root,idx,case,graph,gs,checker,w) is not None
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1,workers)) as pool:
        if not all(pool.map(task,jobs)):raise ValueError('One or more proof trees could not be replayed')
    complete=not missing['X'] and not missing['Z']
    report={'version':VERSION,'status':'PASS_COMPLETE_PROOF_TREES' if complete else 'INCOMPLETE',
            'verified_canonical_roots':{'X':len(roots)-len(missing['X']),'Z':len(roots)-len(missing['Z'])},
            'canonical_roots_expected_per_side':len(roots),'missing':missing,
            'seed_graph_hashes':{s:cases_map[s][1] for s in 'XZ'},
            'generator_source_sha256':sha(GEN_SRC),'checker_source_sha256':sha(CHECK_SRC)}
    K.atomic_json(out/'APM_OKADA_PROOF_REPLAY_REPORT.json',report)
    if not complete and not only_completed:raise ValueError('Root proof package is incomplete')
    return report


def run(data,out,*,w=12,workers=1,start_root=None,root_count=0,node_limit=0,
        seconds_limit=0,progress_every=25,**_unused):
    if w not in (12,14,16,18):raise ValueError('Okada proof-verified kernel catalog supports W=12/14/16/18')
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    model=S.parse_model(data);cases=K.cases_for_model(model)
    sym=O.certified_translation(model,cases)
    gen,checker=binaries(out)
    K.atomic_json(out/'APM_TRANSLATION_SYMMETRY.json',{'version':O.VERSION,**sym})
    graphs={side:make_graph(cases[side],sym,side,out) for side in 'XZ'}
    roots=graphs['X'][2]
    if roots!=graphs['Z'][2]:raise ValueError('Different canonical root lists')
    available=roots if start_root is None else [r for r in roots if r>=start_root]
    if root_count:
        if start_root is None:
            available=[r for r in available if not all(paths(out,s,r)[1].is_file() for s in 'XZ')]
        available=available[:root_count]
    jobs=[]
    for side in 'XZ':
        graph,gh,rootlist=graphs[side]
        for root in available:
            idx=rootlist.index(root)
            jobs.append((side,idx,root,w,out,graph,gh,cases[side],gen,checker,node_limit,seconds_limit))
    print(f'OKADA_A_ROOTS_QUEUED={len(jobs)} CANONICAL_TOTAL={len(roots)*2} PERIOD={sym["period"]} W={w}',flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1,workers)) as pool:
        for index,result in enumerate(pool.map(one_root,jobs),1):
            if index<=4 or index%max(1,progress_every)==0:
                print(f'OKADA_A_ROOT={result[0]}:{result[1]} STATUS={result[2]} NODES_TOTAL={result[3]} NODES_THIS_RUN={result[4]} RESUMED_FROM={result[5]} TASK={index}/{len(jobs)}',flush=True)
    # Verify the proof for EVERY canonical root before translating full orbits.
    # If not complete, still export safe partial root counts with NO certification.
    check=verify_proof_package(data,out,only_completed=True,workers=workers,w=w)
    for side in 'XZ':
        for b in range(sym['L']):
            # block_can_close translates only when every canonical has proved complete.
            if all(paths(out,side,r)[1].is_file() for r in O.canonical_roots(b,sym['h'],sym['period'])):
                O.block_can_close(out,side,b,cases[side],w,sym)
    report=K.run(data,out,w=w,workers=1,start_root=model['n'],root_count=0,export_only=True,
                 max_composed_words=_unused.get('max_composed_words'))
    report['okada_stage_A']={'version':VERSION,'proof_replay':check,'symmetry_period':sym['period']}
    K.atomic_json(out/'APM_KERNEL_CATALOG_REPORT.json',report)
    if report['status']=='PASS_COMPLETE_P_HALF_KERNEL_CATALOG' and check['status']!='PASS_COMPLETE_PROOF_TREES':
        raise ValueError('Legacy root catalog looks complete but Okada proof package is not complete')
    return report
