#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Seed-dependent mod-96/mod-48 necessary obstruction filter (no lookup tables).

For each M, any low-weight doubled kernel word D(a) with wt(a)<=6 must be in
Row(H_M(e)). The double-cover row identity gives
    a in C_M + T_M(e)^t K_M,
    C_M=Row(B_M), K_M=ker(B_M^t).
For T_M(e)=T_M0+sum e_i D_Mi, all right-hand sides lie in the
*e-independent* necessary envelope
    E_M=C_M+T_M0^t K_M+sum_i D_Mi^t K_M.
A failure of a in E_M (or of its mod-48 folded projection) proves no-go,
without enumerating directions and without complete root catalogs.

The projection is a LINEAR fold, not a claim that the original code has a
particular low-weight physical representative of the projected word.
The mod-48 test is cheaper but logically weaker than the full mod-96 test.
"""
from __future__ import annotations
import hashlib
import json
from typing import Iterable
import apm_d14_condition_solver as S

VERSION = 'SEED_PROJECTION_NOGO_v1'


def orbit_signature(config):
    """Invariant coefficient residues under all +96 changes, not code equivalence."""
    seed = config['seed']
    keys = ('a', 'b', 'c', 'd')
    out = {}
    for mod in (96, 48):
        arr = [int(x) % mod for k in keys for x in seed[k]]
        out[f'mod{mod}_residues'] = {k: [int(x) % mod for x in seed[k]] for k in keys}
        out[f'mod{mod}_sha256'] = hashlib.sha256(json.dumps(arr, separators=(',', ':')).encode()).hexdigest()
    out['classification_note'] = ('Equal residue signatures are necessary for identical +96 toggle orbits; '
                                  'different mod96 signatures prove distinct +96 coefficient orbits, '
                                  'NOT inequivalent physical codes.')
    return out


def fold_blocks(mask: int, *, blocks: int, from_period: int, to_period: int) -> int:
    """F_2-fold positions (block, t) -> (block, t mod to_period).

    For this model from_period=96. This is valid for any divisor to_period.
    """
    if not 0 < to_period <= from_period or from_period % to_period:
        raise ValueError('Period must divide source period')
    if mask < 0 or mask >> (blocks * from_period):
        raise ValueError('Mask outside physical domain')
    if from_period == to_period:
        return mask
    out = 0
    for p in S.bit_positions(mask):
        block, j = divmod(p, from_period)
        out ^= 1 << (block * to_period + (j % to_period))
    return out


def projected_envelope(model, side: str, mod: int) -> dict:
    """Projected direction-uniform upper bound of all possible stabilizer folds."""
    geometry = model.get('seed_config')
    period = int(geometry['P']) // 2 if geometry else int(model['n'])
    blocks = model['n'] // period
    if blocks * period != model['n'] or period % mod:
        raise ValueError('Incompatible block geometry / mod projection')
    fold = lambda x: fold_blocks(x, blocks=blocks, from_period=period, to_period=mod)
    rows = model['B' + side]
    deps = S.dependencies(rows)
    # Quotient by projected Row(B), and direction-uniform images of K.
    c_basis = S.row_basis(fold(row) for row in rows)
    matrices = [model['T' + side + '0']] + model['T' + side + 'd']
    projected_effects = [[S.reduce(fold(S.rowsum(matrix, k)), c_basis)
                          for matrix in matrices] for k in deps]
    # Combined map K -> (F2^N/pi(C))^(s+1). Its rank bounds the rank of
    # K -> F2^N/pi(C) at EVERY direction, since individual maps are XORs.
    ambient = blocks * mod
    combined = [sum(vec << (i * ambient) for i, vec in enumerate(effects))
                for effects in projected_effects]
    capacity = len(S.row_basis(combined))
    vectors = [fold(row) for row in rows]
    vectors.extend(fold(S.rowsum(matrix, k)) for matrix in matrices for k in deps)
    basis = S.row_basis(vectors)
    return {'basis': basis, 'c_basis': c_basis, 'fold': fold, 'rank': len(basis),
            'kernel_dimension': len(deps), 'projected_absorption_rank_bound': capacity,
            'ambient_dimension': ambient}


def certify_projected_doubled_nogo(model, low_words_by_side, mods=(48, 96)) -> dict:
    """Return a theorem-backed no-go witness, or undecided.

    low_words_by_side should be VERIFIED kernel words of opposite B, of wt<=6.
    The function checks kernel membership itself for defense-in-depth.
    No positive/distance guarantee is returned under any circumstances.
    """
    geometry = model.get('seed_config')
    if not geometry or tuple(geometry[x] for x in ('J', 'L', 'P')) != (3, 12, 192):
        raise ValueError('Fixed192 projection theorem requires a J3 L12 P192 model')
    output = {'status': 'UNDECIDED_PROJECTION', 'version': VERSION,
              'scope': 'Only given seed and specified +96 coefficient toggle family',
              'distance_claim': 'NONE', 'projection_tests': [],
              'reason': 'Only necessary tests; absence of a witness is inconclusive'}
    # Order matters: inexpensive mod48 first; stronger full mod96 second.
    for mod in mods:
        for side in ('X', 'Z'):
            opposite = 'Z' if side == 'X' else 'X'
            words = sorted({int(a) for a in low_words_by_side.get(side, ())},
                           key=lambda a: (a.bit_count(), a))
            words = [a for a in words if a.bit_count() <= 6]
            for a in words:
                if not a or a >> model['n'] or S.matvec(model['colsB'][opposite], a):
                    raise ValueError(f'{side} lowweight a is not a nonzero ker B_{opposite} word')
            if not words:
                output['projection_tests'].append({'side': side, 'mod': mod,
                                                   'lowweight_words_tested': 0,
                                                   'status': 'NO_WORDS', 'envelope_rank': None})
                continue
            env = projected_envelope(model, side, mod)
            independent = {}
            independent_words = []
            for a in words:
                v = S.reduce(env['fold'](a), env['c_basis'])
                v = S.reduce(v, independent)
                if v:
                    independent[v.bit_length()-1] = v
                    independent_words.append(a)
            quotient_rank = len(independent)
            rank_bound = env['projected_absorption_rank_bound']
            result = {'side': side, 'mod': mod, 'lowweight_words_tested': len(words),
                      'envelope_rank': env['rank'], 'ambient_dimension': env['ambient_dimension'],
                      'kernel_dimension': env['kernel_dimension'],
                      'independent_projected_lowweight_quotient_rank': quotient_rank,
                      'maximum_projected_absorption_rank_bound': rank_bound,
                      'status': 'NO_CONTRADICTION'}
            if quotient_rank > rank_bound:
                result.update(status='OUTSIDE_PROJECTED_RANK_CAPACITY',
                              independent_witness_words_hex=[hex(a) for a in independent_words[:rank_bound+1]])
                output['projection_tests'].append(result)
                output.update(status='IMPOSSIBLE_PROJECTED_RANK_CAPACITY',
                    proof=('All lowweight doubled words must be absorbed into the image of the '
                           f'mod{mod} map K_M -> F2^N/pi(Row(B_M)). The combined map over '
                           'T0 and all direction matrices has rank at most the reported bound '
                           'for ANY direction, but the observed projected lowweight cosets '
                           'span a strictly higher-dimensional space.'),
                    failing_side=side, failing_mod=mod, witness=result)
                return output
            for a in words:
                projection = env['fold'](a)
                residual = S.reduce(projection, env['basis'])
                if residual:
                    result.update({'status':'OUTSIDE_UNIFORM_ENVELOPE',
                                  'original_base_word_hex': hex(a), 'original_base_word_weight': a.bit_count(),
                                  'projected_word_hex': hex(projection),
                                  'nonzero_remainder_hex': hex(residual)})
                    output['projection_tests'].append(result)
                    output.update(status='IMPOSSIBLE_PROJECTION_ENVELOPE',
                        proof=('For all e, a stabilizer D(a) requires a in Row(B_M)+T_M(e)^t ker(B_M^t). '
                               f'Its mod{mod} projection is outside the larger, e-independent '
                               'span(Row(B_M), T_M0^t K_M, D_Mi^t K_M); hence D(a) is a '
                               'nontrivial logical of weight <=12 for every CSS-admissible e.'),
                        failing_side=side, failing_mod=mod, witness=result)
                    return output
            output['projection_tests'].append(result)
    return output
