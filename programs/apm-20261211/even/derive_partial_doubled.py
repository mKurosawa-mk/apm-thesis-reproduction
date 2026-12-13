"""Derive a negative certificate from a previously replayed canonical root."""
import argparse
import json
from pathlib import Path

import apm_construct as C
import apm_kernel_catalog as K
import apm_orbit_resume as receipts
from apm_seed_nogo_D import absorption_upper
from replay_w16_capacity import Reader, array, start_array
from verify_partial_doubled import SCHEMA, digest, verify


def separator(word, basis, n):
    pivots = sorted(basis.items(),reverse=True)
    for i,row in pivots:
        if word>>i&1:
            word ^= row
    if not word:
        return 0
    # Back-substitute the coefficients of the selected residual coordinate.
    dual = word&-word
    for i,row in reversed(pivots):
        if (dual&row).bit_count()&1:
            dual ^= 1<<i
    if dual>>n:
        raise ValueError('Separator exceeds base coordinate space')
    return dual


def derive(source, receipt_file, key, out):
    raw = json.loads((source/'input_normalized.json').read_text(encoding='utf-8-sig'))
    identity = json.loads(receipt_file.read_text(encoding='utf8'))['identity']
    record = receipts.read_receipt(receipt_file,key,identity)
    if not record:
        raise ValueError('Previous proof replay receipt is unavailable or invalid')
    side,root = identity['side'],identity['root']
    base = source/'base_kernel'
    trace = base/'okada_proofs'/side/f'r{root:05d}.trace.gz'
    rooted = K.rooted_path(base,side,root)
    config = C.make_spec(raw)[4]
    model = K.solver.parse_model(config)
    case = K.cases_for_model(model)[side]
    if (case['hash'],16,K.file_sha(rooted),K.file_sha(trace)) != (
            identity['case'],identity['weight'],identity['entry'],identity['trace']):
        raise ValueError('Recorded replay concerns different proof or rooted data')
    upper,_ = absorption_upper(model,side)
    out.mkdir(parents=True,exist_ok=False)
    inspected = 0
    with rooted.open(encoding='utf8') as f:
        reader = Reader(f)
        start_array(reader,'supports')
        for support in array(reader):
            if 2*len(support)>=raw['target_distance']:
                break
            inspected += 1
            sep = separator(sum(1<<i for i in support),upper,model['n'])
            if not sep:
                continue
            cert = {'schema':SCHEMA,'normalized_seed_sha256':digest(raw),'P':raw['P'],
                    'target_distance':raw['target_distance'],'family':raw['modification_family'],
                    'side':side,'support':support,'separator':hex(sep),
                    'provenance':{'source_root':root,'receipt_sha256':K.file_sha(receipt_file),
                                  'root_sha256':identity['entry'],'trace_sha256':identity['trace']}}
            report = verify(raw,cert)
            K.atomic_json(out/'partial_doubled_certificate.json',cert)
            K.atomic_json(out/'derivation.json',dict(report,inspected_supports=inspected,
                                                    source=str(source),new_search_nodes=0))
            return report
    report = {'status':'UNDECIDED','inspected_supports':inspected,'source':str(source),'new_search_nodes':0}
    K.atomic_json(out/'derivation.json',report)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True)
    p.add_argument('--replay-receipt',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    args = p.parse_args()
    source,out = args.source.resolve(),args.out.resolve()
    if source==out or source in out.parents or out in source.parents:
        p.error('Use separate output')
    key = receipts.load_key()
    if key is None:
        p.error('Specify the existing replay key using APM_ORBIT_CACHE_KEY_FILE')
    print(json.dumps(derive(source,args.replay_receipt.resolve(),key,out)))


if __name__=='__main__':
    main()
