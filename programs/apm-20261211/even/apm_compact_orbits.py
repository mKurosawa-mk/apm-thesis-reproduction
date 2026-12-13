"""Exact circuit orbits under a certified uniform base translation."""
import struct

from apm_orbit_catalog import canonical_roots, translated_support


def is_representative(support, h, period):
    """The lexicographic minimum is always in a canonical root."""
    block, root = divmod(support[0], h)
    if root >= period:
        return False
    for col in support:
        b, coordinate = divmod(col, h)
        if b != block:
            break
        residue = coordinate % period
        if residue < root:
            return False
        if residue == root and coordinate != root:
            step = (root - coordinate) // period
            if translated_support(support, h, period, step) < support:
                return False
    return True


def orbit(support, h, period):
    """Emit each member once, including when the stabilizer is nontrivial."""
    yield support
    for step in range(1, h // period):
        member = translated_support(support, h, period, step)
        if member == support:
            break
        yield member


def write_record(stream, support):
    stream.write(bytes((len(support),)) + struct.pack(f'>{len(support)}I', *support))


def read_records(stream):
    for length in iter(lambda: stream.read(1), b''):
        weight = length[0]
        data = stream.read(4 * weight)
        if not 1 <= weight <= 18 or len(data) != 4 * weight:
            raise ValueError('Invalid compact orbit record')
        yield struct.unpack(f'>{weight}I', data)


class CompactBlock:
    """Experimental V5 view. One record per orbit, with lazy full/root iteration."""
    def __init__(self, path, h, period, block):
        self.path, self.h, self.period, self.block = path, h, period, block

    def records(self):
        with self.path.open('rb') as stream:
            yield from read_records(stream)

    def supports(self, root=None):
        if root is not None and root // self.h != self.block:
            return
        for rep in self.records():
            for support in orbit(rep, self.h, self.period):
                if root is None or support[0] == root:
                    yield support


def write_verified_block(path, source, side, block, case, w, sym):
    """Build a new compact fixture from verified canonical files.

    The caller must separately establish canonical DFS completeness and the
    graph automorphism. This file by itself has no proof authority.
    """
    import apm_kernel_catalog as K
    from tempfile import NamedTemporaryFile
    import os
    h, period = sym['h'], sym['period']
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            pending = stream.name
            for root in canonical_roots(block, h, period):
                doc = K.verify_entry(K.rooted_path(source, side, root), side, root, case, w)
                supports = [tuple(sorted(support)) for support in doc['supports']]
                if len(set(supports)) != len(supports):
                    raise ValueError(f'Duplicate canonical circuit {side}:{root}')
                for support in supports:
                    if is_representative(support, h, period):
                        write_record(stream, support)
                del doc, supports
        os.replace(pending, path)
        pending = None
    finally:
        if pending is not None:
            os.unlink(pending)
    return CompactBlock(path, h, period, block)
