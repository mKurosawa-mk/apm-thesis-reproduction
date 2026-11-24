"""Pinned weight-16 extension of the unmodified teacher colored-pattern catalogue.

Generated using the ORIGINAL, SHA-pinned vendor/patterns_girth6.cpp with argument
16, not by altering the C++ distance engine or its original catalog. W4..W14
entries are byte-for-byte equal to the vendor's original catalog after header.

For weight<=14 the ORIGINAL catalog is always used. D=16 lower-bound audits
need only weights through 14. Exact-weight-16 audits use the extended catalog
and fail CLOSED if it is absent, changed, incomplete, or mismatches the vendor
prefix. No missing weight is ever interpreted as a complete empty search.
"""
from __future__ import annotations
from pathlib import Path
import hashlib

from audit_lib import ORIGINAL, pattern_inventory

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL_CATALOG = ORIGINAL / 'patterns_girth6.txt'
EXTENDED_CATALOG = ROOT / 'patterns_extended' / 'patterns_girth6_w16.txt'
EXTENDED_SHA256 = 'b7a909d11b0827d8cd5fba670bb878f5ab4d6e805c1708c237abb3c2df386401'
ORIGINAL_SHA256 = '6d11c495348f8582450fc69b5d1c196bc1bd3c5e7d44ee16c19fb8fcbc49e297'
COUNTS = {4: 1, 6: 2, 8: 17, 10: 61, 12: 618, 14: 5914, 16: 81678}


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def verify_extended_catalog() -> Path:
    """Verify pinned bytes, source prefix, and pattern inventory, not just existence."""
    if not EXTENDED_CATALOG.is_file():
        raise ValueError('W16_CATALOG_MISSING: reinstall the D16 patch (patterns_extended/)')
    if file_sha256(ORIGINAL_CATALOG) != ORIGINAL_SHA256:
        raise ValueError('W14_ORIGINAL_CATALOG_CHANGED')
    if file_sha256(EXTENDED_CATALOG) != EXTENDED_SHA256:
        raise ValueError('W16_CATALOG_SHA256_MISMATCH')
    inv = pattern_inventory(EXTENDED_CATALOG, 16)
    if inv != COUNTS:
        raise ValueError(f'W16_CATALOG_INVENTORY_MISMATCH: {inv}')
    # Verify that the original catalog appears exactly as a prefix (except header).
    with ORIGINAL_CATALOG.open('rb') as original, EXTENDED_CATALOG.open('rb') as extended:
        next(original)
        next(extended)
        for line_index, line in enumerate(original, 1):
            if line != extended.readline():
                raise ValueError(f'W16_CATALOG_PREFIX_MISMATCH: original entry {line_index}')
    return EXTENDED_CATALOG


def catalog_for_max_weight(max_weight: int) -> Path:
    if max_weight in (4, 6, 8, 10, 12, 14):
        return ORIGINAL_CATALOG
    if max_weight == 16:
        return verify_extended_catalog()
    raise ValueError(f'UNSUPPORTED_PATTERN_WEIGHT: {max_weight}')


def inventory_for_audit(target: int, exact: bool) -> dict[int, int]:
    if target not in (6, 8, 10, 12, 14, 16):
        raise ValueError(f'UNSUPPORTED_TARGET: {target}')
    if target == 16 and exact:
        return pattern_inventory(verify_extended_catalog(), 16)
    return pattern_inventory(ORIGINAL_CATALOG, 14)
