#!/usr/bin/env python3
"""Compare true per-weight work totals between a sequential v1 run and root-parallel v2.

This counts equality is a regression check, not an independent proof of engine correctness.
"""
import argparse
import json
import sys
from pathlib import Path

FIELDS=('nodes','embeddings','filtered','stabilizers')

def extract(folder,side,phase):
    folder=Path(folder)
    report=json.loads((folder/'report.json').read_text(encoding='utf-8'))
    stage=report['side_results'][side]['stages'][phase]
    if stage['status']!='PASS_FULL_SEARCH':
        raise ValueError(f'{folder}/{side}/{phase} not completed: {stage["status"]}')
    if 'aggregated_complete_weight_metrics' in stage:
        result={int(w):{k:int(metrics[k]) for k in FIELDS} for w,metrics in stage['aggregated_complete_weight_metrics'].items()}
    else:
        src=folder/side/f'{phase}.txt.filtered.results.jsonl'
        rows=[json.loads(line) for line in src.read_text(encoding='utf-8').splitlines() if line.strip()]
        if any(r['found'] for r in rows):
            raise ValueError('not exhaustive no-witness case')
        result={r['weight']:{k:r[k] for k in FIELDS} for r in rows}
    return report['geometry']['hashes'],result

def compare(a,b,phase='lower'):
    results={}
    for side in 'XZ':
        ah,am=extract(a,side,phase)
        bh,bm=extract(b,side,phase)
        if ah!=bh:
            raise ValueError('cannot compare different matrices')
        if am!=bm:
            diffs={w:{k:[am.get(w,{}).get(k),bm.get(w,{}).get(k)] for k in FIELDS}
                        for w in set(am)|set(bm) if am.get(w)!=bm.get(w)}
            raise ValueError(f'WORK_TOTALS_DIFFER {side}: {diffs}')
        results[side]={'matched_weights':sorted(am),'work_counts':{str(w):m for w,m in sorted(am.items())}}
    return {'status':'PASS_IDENTICAL_WORK_COUNTS','phase':phase,'matrix_sha256':ah,'sides':results,
            'left':str(Path(a).resolve()),'right':str(Path(b).resolve())}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--left',required=True,help='sequential/parallel run directory')
    p.add_argument('--right',required=True)
    p.add_argument('--phase',default='lower',choices=['lower','exact'])
    p.add_argument('--save',help='optional output JSON file (outside the sealed audit folders)')
    a=p.parse_args()
    try:
        result=compare(a.left,a.right,a.phase)
        if a.save:
            Path(a.save).write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
        print('[PASS_IDENTICAL_WORK_COUNTS]',a.phase,
              {s:result['sides'][s]['matched_weights'] for s in 'XZ'})
    except (ValueError,KeyError,OSError) as e:
        print('[COMPARISON_FAILED]',e,file=sys.stderr)
        sys.exit(2)

if __name__=='__main__':
    main()
