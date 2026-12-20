"""Independently replay saved W16 proof trees and certify a catalog-size floor.

Never invokes the DFS generator. Source files are only opened for reading.
The output answers the resource gate, not minimum distance or NO_GO.
"""
import argparse
from functools import cache
import gzip
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import time

import apm_compact_orbits as compact
import apm_construct as C
import apm_kernel_catalog as K
import apm_okada_A_adapter as A
import apm_orbit_catalog as O
import apm_orbit_resume as receipts
from apm_stream_catalog import Reader

W = 16
CODE = {w: struct.Struct('>'+str(w)+'H') for w in range(1,W+1)}


def start_array(reader, name):
    reader.expect('{')
    metadata = {}
    while True:
        key = reader.value()
        if not isinstance(key,str) or key in metadata:
            raise ValueError('Duplicate or invalid JSON key')
        reader.expect(':')
        if key == name:
            reader.expect('[')
            return metadata
        metadata[key] = reader.value()
        reader.expect(',')


def array(reader):
    if reader.peek()!=']':
        while True:
            yield reader.value()
            if reader.peek()==']':
                break
            reader.expect(',')
    reader.expect(']')


def finish_object(reader, metadata):
    while reader.peek()==',':
        reader.expect(',')
        key = reader.value()
        if not isinstance(key,str) or key in metadata:
            raise ValueError('Duplicate or invalid JSON key')
        reader.expect(':')
        metadata[key] = reader.value()
    reader.expect('}')
    if reader.peek():
        raise ValueError('Trailing JSON contents')


@cache
def shorter_lengths(order, weight):
    # The cyclic action is free on columns, so a support stabilizer has
    # order dividing both the group order and the support's weight.
    return tuple(length for length in range(1,order)
                 if order%length==0 and weight%(order//length)==0)


def orbit_size(support, h, period):
    order = h//period
    for length in shorter_lengths(order,len(support)):
        if O.translated_support(support,h,period,length)==support:
            return length
    return order


def proof_hits(checker_output, scratch, side, root):
    started = time.monotonic()
    with checker_output.open(encoding='utf8') as stream:
        reader = Reader(stream)
        metadata = start_array(reader,'hits')
        previous = ()
        from contextlib import ExitStack
        with ExitStack() as stack:
            out = {w:stack.enter_context((scratch/f'w{w}.bin').open('wb')) for w in CODE}
            count = 0
            for support in array(reader):
                word = tuple(support)
                if not 1<=len(word)<=W or word<=previous or word[0]!=root:
                    raise ValueError('Unexpected verified checker support')
                out[len(word)].write(CODE[len(word)].pack(*word))
                previous = word
                count += 1
                if count%250000==0:
                    print(f'W16_CHECKER_HITS {side}:{root} count={count} seconds={time.monotonic()-started:.2f}',flush=True)
        metadata['hits'] = count
        finish_object(reader,metadata)
    if count!=metadata['circuits']:
        raise ValueError('Checker count disagrees with hits')
    return metadata


def compare_root(doc, scratch, sym, side, root, case_hash, graph_hash, trace_hash, index, proof, checker_hash):
    from contextlib import ExitStack
    h, period = sym['h'],sym['period']
    count = reps = expanded = 0
    started = time.monotonic()
    with doc.open(encoding='utf8') as stream, ExitStack() as stack:
        reader = Reader(stream)
        metadata = start_array(reader,'supports')
        metadata['supports'] = None
        expected = {w:stack.enter_context((scratch/f'w{w}.bin').open('rb')) for w in CODE}
        last = (0,())
        for support in array(reader):
            word = tuple(support)
            w = len(word)
            if w not in CODE or (w,word)<=last or CODE[w].pack(*word)!=expected[w].read(CODE[w].size):
                raise ValueError(f'Saved circuits differ from independent replay: {side}:{root}')
            last = (w,word)
            count += 1
            if compact.is_representative(word,h,period):
                reps += 1
                expanded += orbit_size(word,h,period)
            if count%250000==0:
                print(f'W16_COMPARE {side}:{root} count={count} representatives={reps} '
                      f'covered={expanded} seconds={time.monotonic()-started:.2f}',flush=True)
        if any(f.read(1) for f in expected.values()):
            raise ValueError('Saved support array ended before checker output')
        finish_object(reader,metadata)
    origin = metadata['okada_proof']
    if (metadata['complete'] is not True or
        (metadata['side'],metadata['root'],metadata['w'],metadata['domain_sha256'],metadata['version'],
         metadata['nodes'],metadata['nodes_total'],count)!=
        (side,root,W,case_hash,K.VERSION,proof['nodes'],proof['nodes'],proof['circuits']) or
        (origin['graph_sha256'],origin['trace_sha256'],origin['root_index'],origin['checker_source_sha256'])!=
        (graph_hash,trace_hash,index,checker_hash)):
        raise ValueError('Proof, root metadata and expected domain do not agree')
    return dict(root=root,side=side,nodes=proof['nodes'],canonical_circuits=count,
                orbit_representatives=reps,distinct_translated_circuits=expanded)


def replay_root(trace, doc, graph, graph_hash, case, sym, side, root, index, checker,
                checker_hash, out, key, reserve):
    record = out/f'{side}-{root:05d}.json'
    identity = dict(root=root,side=side,weight=W,case=case['hash'],symmetry=sym,
                    graph=graph_hash,checker=checker_hash,binary=K.file_sha(checker),
                    program=K.file_sha(__file__),orbit_module=K.file_sha(compact.__file__),
                    catalog_module=K.file_sha(O.__file__),trace=K.file_sha(trace),entry=K.file_sha(doc))
    old = receipts.read_receipt(record,key,identity)
    if old:
        print(f'W16_RESUME_VERIFIED {side}:{root}',flush=True)
        return old['result']
    started = time.monotonic()
    print(f'W16_REPLAY_START {side}:{root} compressed_bytes={trace.stat().st_size}',flush=True)
    with tempfile.TemporaryDirectory(prefix=f'w16-{side}-{root:05d}-',dir=out) as tmp:
        scratch = Path(tmp)
        raw, checked = scratch/'proof.bin',scratch/'checked.json'
        with gzip.open(trace,'rb') as source, raw.open('wb') as dest:
            size = 0
            while chunk := source.read(4<<20):
                dest.write(chunk)
                size += len(chunk)
                if size%(256<<20)==0 and shutil.disk_usage(out).free<reserve:
                    raise OSError('Disk reserve reached while inflating proof')
        print(f'W16_CHECKER_START {side}:{root} raw_bytes={size} seconds={time.monotonic()-started:.2f}',flush=True)
        with checked.open('wb') as output, (out/f'{side}-{root:05d}.checker.stderr').open('ab') as err:
            subprocess.run([str(checker),str(graph),str(raw),str(index),str(W),'10000000000'],
                           stdout=output,stderr=err,check=True)
        proof = proof_hits(checked,scratch,side,root)
        if (proof['status'],proof['root_index'],proof['root'],proof['W'])!=('VERIFIED_COMPLETE_ROOT',index,root,W):
            raise ValueError('Independent replay returned unexpected scope')
        result = compare_root(doc,scratch,sym,side,root,case['hash'],graph_hash,identity['trace'],index,proof,checker_hash)
    if K.file_sha(trace)!=identity['trace'] or K.file_sha(doc)!=identity['entry']:
        raise ValueError('Source files were modified during proof replay')
    result['elapsed_seconds'] = time.monotonic()-started
    receipts.save_receipt(record,key,identity,result=result)
    print('W16_VERIFIED_ROOT='+json.dumps(result,sort_keys=True),flush=True)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True,help='Existing seed run')
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--cap',type=int,required=True)
    p.add_argument('--reserve-gib',type=int,default=50)
    p.add_argument('--pilot-x-root',type=int)
    args = p.parse_args()
    source,out = args.source.resolve(),args.out.resolve()
    if source==out or source in out.parents or out in source.parents or args.cap<1 or args.reserve_gib<1:
        p.error('Use a separate output directory and positive cap/reserve')
    key = receipts.load_key()
    if key is None:
        p.error('APM_ORBIT_CACHE_KEY_FILE must point to the isolated replay key')
    doc = json.loads((source/'input_normalized.json').read_text(encoding='utf-8-sig'))
    if (doc['id'],doc['P'],doc['target_distance'],doc['modification_family'])!=('P176_SEED_0020',176,18,'full_half'):
        p.error('This validation is scoped to P176 D18 seed 0020')
    config = C.make_spec(doc)[4]
    model = K.solver.parse_model(config)
    cases = K.cases_for_model(model)
    sym = O.certified_translation(model,cases)
    out.mkdir(parents=True,exist_ok=True)
    checkpoint = out/'W16_CAPACITY_STATUS.json'
    report = dict(status='PROOF_REPLAY_RUNNING',new_search_nodes=0,cap=args.cap,
                  scope='Independent proof replay and distinct circuit floor only',
                  seed=doc['id'],normalized_input_sha256=K.packed_sha(doc),symmetry=sym,roots=[],
                  floor={'X':0,'Z':0})
    K.atomic_json(checkpoint,report)
    try:
        checker = A.compile_binary(out,A.CHECK_SRC,'checker')
        checker_hash = K.file_sha(A.CHECK_SRC)
        graphs = {s:A.make_graph(cases[s],sym,s,out) for s in 'XZ'}
        for side in 'XZ':
            graph, graph_hash, roots = graphs[side]
            ordered = list(enumerate(roots))
            if side=='X' and args.pilot_x_root is not None:
                if args.pilot_x_root not in roots:
                    raise ValueError('Pilot is not a canonical X root')
                ordered.sort(key=lambda pair:pair[1]!=args.pilot_x_root)
            for index,root in ordered:
                trace,rooted = A.paths(source/'base_kernel',side,root)
                report['active_root'] = [side,root]
                K.atomic_json(checkpoint,report)
                result = replay_root(trace,rooted,graph,graph_hash,cases[side],sym,side,root,index,
                                     checker,checker_hash,out,key,args.reserve_gib*(1<<30))
                report['roots'].append(result)
                report['floor'][side] += result['distinct_translated_circuits']
                print(f'W16_CIRCUIT_FLOOR {side} {report["floor"][side]} cap={args.cap}',flush=True)
                if report['floor'][side]>args.cap:
                    report.update(status='VERIFIED_CAP_EXCEEDED',migration='BLOCKED_WITH_FORMAL_CAP',
                                  seed_status='UNDECIDED_RESOURCE_LIMIT')
                    return 0
        report.update(status='COMPLETE_CIRCUIT_COUNTS',migration='REQUIRES_CLOSURE_AND_A_B_C_CHECK')
        return 0
    except (OSError,ValueError,KeyError,subprocess.CalledProcessError) as exc:
        report.update(status='UNDECIDED_REPLAY_FAILED',error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        K.atomic_json(checkpoint,report)


if __name__ == '__main__':
    raise SystemExit(main())
