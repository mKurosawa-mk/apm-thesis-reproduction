"""Parallel root partitioning and conservative aggregation for unmodified C++ engine.

No source file in vendor/ is imported or changed. This is exclusively an I/O
adapter: complete rooted searches are partitioned by their root column ID.
"""
from __future__ import annotations

import json
from pathlib import Path
from audit_lib import inspect_results, sha256


def root_ranges(n, chunk_roots):
    if type(n) is not int or n < 1 or type(chunk_roots) is not int or chunk_roots < 1:
        raise ValueError('invalid root partition')
    return [(i, min(i + chunk_roots, n)) for i in range(0, n, chunk_roots)]


def expected_chunk_text(full_text, start, stop, n):
    """Keep all check rows and column neighborhoods byte-identical to allroots."""
    try:
        header, roots, rest = full_text.split('\n', 2)
        width, row_count, nr = map(int, header.strip().split())
    except (ValueError, IndexError) as e:
        raise ValueError('invalid full-root engine input header') from e
    if width != n or nr != n or row_count % 3 or row_count < 3:
        raise ValueError('full-root engine input header mismatch')
    if roots.strip() != ' '.join(str(i) for i in range(n)):
        raise ValueError('full-root engine input does not enumerate all column IDs')
    if not (0 <= start < stop <= n):
        raise ValueError('invalid chunk limits')
    return f'{n} {row_count} {stop - start}\n' + ' '.join(map(str, range(start, stop))) + '\n' + rest


def chunk_paths(out, side, phase, index):
    base = Path(out) / side / phase
    stem = f'chunk_{index:04d}.txt'
    inp = base / stem
    return inp, Path(str(inp) + '.filtered.results.jsonl'), base / f'chunk_{index:04d}.log'


def create_chunk_inputs(out, side, phase, n, chunk_roots):
    full = (Path(out) / side / 'allroots.txt').read_text(encoding='utf-8')
    chunks = []
    for index, (start, stop) in enumerate(root_ranges(n,chunk_roots)):
        inp, rec, log = chunk_paths(out, side, phase, index)
        inp.parent.mkdir(parents=True, exist_ok=True)
        inp.write_text(expected_chunk_text(full,start,stop,n),encoding='utf-8',newline='\n')
        chunks.append({'index':index,'roots_start':start,'roots_stop_exclusive':stop,
                       'root_count':stop-start,'input_sha256':sha256(inp)})
    return chunks


def verify_chunk_inputs(out, side, phase, chunks, n, chunk_roots):
    """Verify both that chunk inputs are unchanged and that roots partition [0,n)."""
    if not isinstance(chunks,list):
        raise ValueError('missing chunk metadata')
    ranges = root_ranges(n,chunk_roots)
    if len(chunks) != len(ranges):
        raise ValueError(f'{side}/{phase}: wrong number of root chunks')
    full = (Path(out) / side / 'allroots.txt').read_text(encoding='utf-8')
    for idx, ((start,stop), chunk) in enumerate(zip(ranges,chunks)):
        inp,_,_ = chunk_paths(out,side,phase,idx)
        if (type(chunk.get('index')) is not int or chunk['index'] != idx or
            type(chunk.get('roots_start')) is not int or chunk['roots_start'] != start or
            type(chunk.get('roots_stop_exclusive')) is not int or chunk['roots_stop_exclusive'] != stop or
            type(chunk.get('root_count')) is not int or chunk['root_count'] != stop-start):
            raise ValueError(f'{side}/{phase}: CHUNK_ROOT_COVERAGE_MISMATCH at {idx}')
        if not inp.is_file() or inp.read_text(encoding='utf-8') != expected_chunk_text(full,start,stop,n):
            raise ValueError(f'{side}/{phase}: CHUNK_ROOT_INPUT_CHANGED at {idx}')
        if sha256(inp) != chunk.get('input_sha256'):
            raise ValueError(f'{side}/{phase}: CHUNK_ROOT_HASH_CHANGED at {idx}')


def inspect_chunked_stage(out, side, phase, phase_meta, inventory, matrix, n, chunk_roots):
    """A lower-bound PASS requires an exhaustive success for EVERY disjoint chunk.

    Independently validated witnesses may establish upper bounds without success of
    the other chunks. An exact lower bound at a found weight requires every chunk
    to finish all strictly lighter weights without a witness.
    """
    chunks = phase_meta['chunks']
    verify_chunk_inputs(out,side,phase,chunks,n,chunk_roots)
    weight = phase_meta['max_weight']
    if type(weight) is not int or weight not in inventory:
        raise ValueError('invalid phase max weight')
    wanted = list(range(4,weight+1,2))
    detail=[]
    all_complete=True
    found=[]
    for idx,chunk in enumerate(chunks):
        inp,rec,log = chunk_paths(out,side,phase,idx)
        # A crashed/killed worker may not have created its results file yet.
        # Treat this as incomplete (never PASS); malformed existing evidence is rejected.
        if not rec.is_file() or not log.is_file():
            summary={'status':'INCOMPLETE','certified_lower_bound':None,'witness':None,
                     'complete_weights':[],'complete_through':2,'exit_code':chunk['exit_code'],
                     'records_sha256':sha256(rec) if rec.is_file() else None,
                     'log_sha256':sha256(log) if log.is_file() else None,
                     'max_search_weight':weight}
        else:
            summary = inspect_results(rec,log,chunk['exit_code'],inventory,weight,matrix,side,n)
        summary['root_count'] = chunk['root_count']
        summary['roots_start']=chunk['roots_start']
        summary['roots_stop_exclusive']=chunk['roots_stop_exclusive']
        summary['chunk_index']=idx
        if summary['status']!='PASS_FULL_SEARCH':
            all_complete=False
        if summary['witness']:
            found.append(summary['witness'])
        detail.append(summary)
    # A verified physical witness is an upper bound, independently of other chunks.
    witness=min(found,key=lambda w:(w['weight'],w['support_zero_based'])) if found else None
    common_completed=[]
    for w in wanted:
        if all(w in d['complete_weights'] for d in detail):
            common_completed.append(w)
        else:
            break
    # Aggregate complete per-weight counts only if every chunk has a completed record.
    # Per-pattern work is disjoint over roots, so totals must match single-root-set run.
    metrics={}
    for w in common_completed:
        totals={k:0 for k in ('nodes','embeddings','filtered','stabilizers')}
        for idx in range(len(chunks)):
            _,rec,_=chunk_paths(out,side,phase,idx)
            rows=[json.loads(t) for t in rec.read_text(encoding='utf-8').splitlines() if t.strip()]
            r=next((r for r in rows if r.get('weight')==w and r.get('found') is False),None)
            if r is None:
                raise ValueError('missing completed weight metrics')
            for k in totals:
                if type(r.get(k)) is not int or r[k]<0:
                    raise ValueError('invalid per-pattern aggregate metrics')
                totals[k]+=r[k]
        metrics[str(w)]={'patterns_completed_per_chunk':inventory[w], **totals}
    if all_complete:
        if len(common_completed)!=len(wanted):
            raise ValueError('chunks reported full completion but common weight coverage missing')
        status='PASS_FULL_SEARCH'
        lower=weight+2
    elif witness:
        status='FOUND_VALID_WITNESS'
        # Lower bound at witness weight is safe only if every chunk completed all
        # lighter weights, and every chunk returned 0 with full records.
        lighter=list(range(4,witness['weight'],2))
        safe=all(d['exit_code']==0 and all(w in d['complete_weights'] for w in lighter) for d in detail)
        lower=witness['weight'] if safe else None
    else:
        status='INCOMPLETE'
        lower=None
    return {'status':status,'certified_lower_bound':lower,'witness':witness,
            'complete_weights':common_completed, 'complete_through':common_completed[-1] if common_completed else 2,
            'max_search_weight':weight,'root_count':n,'chunk_count':len(chunks),
            'chunks_completed':sum(d['status']=='PASS_FULL_SEARCH' for d in detail),
            'chunks_with_witness':sum(d['status']=='FOUND_VALID_WITNESS' for d in detail),
            'chunks_incomplete':sum(d['status']=='INCOMPLETE' for d in detail),
            'aggregated_complete_weight_metrics':metrics, 'chunks':detail}
