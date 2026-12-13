"""Experimental V5 compact circuit catalog and legacy-compatible kernel stream."""
import argparse
import json
import os
from pathlib import Path

import apm_compact_orbits as compact
import apm_kernel_catalog as K
import apm_orbit_catalog as O
from apm_construct import make_spec
from apm_split_closure import compose_words, write_catalog


def export(config, source, out, w, cap):
    """No rooted JSON is produced; output is conditional on canonical completeness."""
    if w not in (12, 14, 16, 18):
        raise ValueError('Expected W=12, 14, 16 or 18')
    source, out = source.resolve(), out.resolve()
    if source == out or source in out.parents or out in source.parents:
        raise ValueError('Use a separate output outside the source')
    model = K.solver.parse_model(config)
    cases = K.cases_for_model(model)
    sym = O.certified_translation(model,cases)
    out.mkdir(parents=True,exist_ok=False)
    blocks = {}
    for side in 'XZ':
        blocks[side] = [
            compact.write_verified_block(out / 'compact' / f'{side}-{block:02d}.bin',
                                         source,side,block,cases[side],w,sym)
            for block in range(sym['L'])]
    pending = out / 'catalog.pending'
    catalog = out / 'APM_COMPLETE_KERNEL_CATALOG.json'

    def circuits(side):
        for block in blocks[side]:
            yield from block.supports()

    report = {'weight':w,'symmetry':sym,'config_sha256':K.packed_sha(config),
              'scope':'Exact conditional closure. Canonical DFS and C are not audited here.'}
    try:
        with pending.open('w',encoding='utf8') as stream:
            report['histograms'] = write_catalog(stream, {
                side: lambda side=side: compose_words(lambda: circuits(side),w,model['n'],out,max_words=cap)
                for side in 'XZ'})
        report['catalog_sha256'] = K.file_sha(pending)
        os.replace(pending,catalog)
        report['status'] = 'CONDITIONAL_COMPACT_CATALOG'
    except MemoryError as exc:
        report.update(status='UNDECIDED_RESOURCE_LIMIT',reason=str(exc))
    finally:
        pending.unlink(missing_ok=True)
    K.atomic_json(out/'COMPACT_REPORT.json',report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',required=True,type=Path)
    parser.add_argument('--base-kernel',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--max-weight',required=True,type=int)
    parser.add_argument('--max-composed-words',type=int,default=100_000_000)
    args = parser.parse_args()
    _,_,_,_,config = make_spec(json.loads(args.input.read_text(encoding='utf-8-sig')))
    result = export(config,args.base_kernel,args.out,args.max_weight,args.max_composed_words)
    print(json.dumps(result,ensure_ascii=False))
    return 0 if 'catalog_sha256' in result else 2


if __name__ == '__main__':
    raise SystemExit(main())
