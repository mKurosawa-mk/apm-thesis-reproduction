"""Rerun one published construction or trial input with the pinned even-P engine."""

import argparse
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ENGINE = ROOT / 'programs/apm-20261211/even/run_general_seed.py'


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--code', type=int, metavar='P')
    source.add_argument('--trial', metavar='Pnnn_Dnn')
    parser.add_argument('--seed', help='Trial seed ID, required with --trial')
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--use-saved-obstruction', action='store_true',
                        help='Independently check the saved obstruction for P176_D18 seed0020')
    args = parser.parse_args()
    if args.workers < 1 or bool(args.trial) != bool(args.seed):
        parser.error('Use a positive worker count and supply --seed only with --trial.')

    options = ['--root-batch', '16', '--node-limit', '2000000000', '--seconds-limit', '3600']
    if args.code is not None:
        path = ROOT / 'data/codes' / f'P{args.code}' / 'initial_seed.json'
        if not path.is_file():
            parser.error(f'Unknown published code P={args.code}.')
        seed = read_json(path)
    else:
        trial_index = read_json(ROOT / 'data/trial_config.json')
        if args.trial not in trial_index:
            parser.error(f'Unknown trial {args.trial}.')
        config = trial_index[args.trial]
        path = ROOT / config['inputs']
        with path.open(encoding='utf-8') as stream:
            seeds = (json.loads(line) for line in stream)
            record = next((item for item in seeds if item['input']['id'] == args.seed), None)
        if record is None:
            parser.error(f'Unknown seed {args.seed} in {args.trial}.')
        seed = record['input']
        options = config['rerun_options']
        print('Recorded verdict:', record['expected_status'], flush=True)

    if args.use_saved_obstruction:
        if (args.trial, args.seed) != ('P176_D18', 'P176_SEED_0020'):
            parser.error('A saved obstruction is provided only for P176_D18 seed0020.')
        certificate = ROOT / 'data/trials/P176_D18_seed0020_obstruction.json'
        options = [*options, '--partial-doubled-certificate', str(certificate)]

    if args.out.exists():
        parser.error('Choose a new output directory for an independent rerun.')
    args.out.mkdir(parents=True)
    seed_path = args.out / 'reproduction_input.json'
    seed_path.write_text(json.dumps(seed, indent=2) + '\n', encoding='utf-8')
    command = [
        sys.executable, '-B', str(ENGINE), '--input', str(seed_path.resolve()),
        '--P', str(seed['P']), '--d', str(seed['target_distance']),
        '--family', seed['modification_family'], '--out', str((args.out / 'run').resolve()),
        '--a-engine', 'okada', '--workers', str(args.workers), *options,
    ]
    return subprocess.run(command, check=False).returncode


if __name__ == '__main__':
    raise SystemExit(main())
