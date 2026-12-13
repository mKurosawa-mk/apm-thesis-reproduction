"""Exact, lexicographically ordered four-column correction enumeration."""
from bisect import bisect_right
from collections import defaultdict
from itertools import combinations


def four_columns(outside, classes, target, work_limit=None):
    """Join pairs (a,b) and (c,d) with complementary XOR and a<b<c<d.

    Indices refer to positions in outside. Every four-column combination
    has exactly one such split, including when column classes repeat.
    """
    from apm_d14_condition_solver import ResourceLimit

    n = len(outside)
    pair_work = 2 * (n * (n - 1) // 2)
    if work_limit is not None and pair_work > work_limit:
        raise ResourceLimit(f'EXACT_R4_MEET_IN_MIDDLE_RESOURCE_LIMIT pair_work={pair_work} limit={work_limit}')
    buckets = defaultdict(list)
    for c, d in combinations(range(n), 2):
        key = classes[outside[c]] ^ classes[outside[d]]
        buckets[key].append(c * n + d)
    work = pair_work
    for a, b in combinations(range(n), 2):
        key = target ^ classes[outside[a]] ^ classes[outside[b]]
        entries = buckets.get(key, ())
        start = bisect_right(entries, (b + 1) * n - 1)
        work += len(entries) - start
        if work_limit is not None and work > work_limit:
            raise ResourceLimit(f'EXACT_R4_MEET_IN_MIDDLE_RESOURCE_LIMIT join_work={work} limit={work_limit}')
        for index in range(start, len(entries)):
            c, d = divmod(entries[index], n)
            yield outside[a], outside[b], outside[c], outside[d]
