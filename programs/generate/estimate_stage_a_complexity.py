#!/usr/bin/env python3
"""Combinatorial upper bounds for J=3,L=12 Okada Stage-A + R corrections.

These are combinatorial bounds, NOT execution-time predictions, and not a d>=20 claim.
"""
from __future__ import annotations
import argparse
import math


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--P', type=int, required=True)
    ap.add_argument('--W', type=int, required=True)
    ap.add_argument('--period', type=int, default=None,
                    help='Certified symmetry period t. Omit for worst-case t=P/2')
    ap.add_argument('--base-weight', type=int, default=6,
                    help='Base kernel weight s for R correction example')
    a=ap.parse_args()
    if a.P < 12 or a.P%4 or a.W < 1 or (a.period is not None and not 1<=a.period<=a.P//2):
        ap.error('Require P>=12, P divisible by 4, W>=1, 1<=period<=P/2')
    n=6*a.P
    m=3*a.P//2
    t=a.period if a.period is not None else a.P//2
    roots_per_side=12*t
    total_roots=2*roots_per_side
    branch=11
    per_root=(branch**a.W-1)//(branch-1)
    raw_catalog=sum(math.comb(n,w) for w in range(1,min(n,a.W)+1))
    s=a.base_weight
    rmax=max(0,(a.W-s)//2)
    raw_corrections=sum(math.comb(n-s,r) for r in range(min(n-s,rmax)+1)) if s<=n else 0
    print(f'BASE_GRAPH n={n}, m={m}, check_degree=12, column_degree=3')
    print(f'P={a.P} W={a.W} period_t={t} representative_roots_X={roots_per_side} Z={roots_per_side}')
    print(f'ROOT_DFS_BRANCH_MAX=11')
    print(f'ROOT_NODE_UPPER_BOUND={per_root:,}')
    print(f'TOTAL_DFS_NODE_UPPER_BOUND={total_roots*per_root:,}')
    print(f'LOW_WEIGHT_ALL_SUPPORTS_COMBINATORIAL_UPPER_BOUND={raw_catalog:,}')
    print(f'R_CORRECTION_BASE_WEIGHT={s} rmax={rmax} COMBINATIONS_UPPER_BOUND={raw_corrections:,}')
    print('NOTE: worst-case upper bounds, not estimates of likely nodes or runtime.')

if __name__=='__main__':
    main()
