"""Try a bounded prefix of available rooted supports for a universal witness."""
import json

import apm_kernel_catalog as K
import apm_orbit_catalog as O
from apm_seed_nogo_D import absorption_upper
from derive_partial_doubled import separator
from replay_w16_capacity import Reader, array, start_array
from verify_partial_doubled import SCHEMA, digest, verify


def search(data, model, base, symmetry, seen, *, per_root=256):
    """A missed witness only removes an opportunity for early rejection."""
    for side in 'XZ':
        upper = None
        for block in range(symmetry['L']):
            for root in O.canonical_roots(block,symmetry['h'],symmetry['period']):
                path = K.rooted_path(base,side,root)
                if (side,root) in seen or not path.is_file():
                    continue
                seen.add((side,root))
                try:
                    with path.open(encoding='utf8') as stream:
                        reader = Reader(stream)
                        start_array(reader,'supports')
                        for count,support in enumerate(array(reader)):
                            if (count>=per_root or not isinstance(support,list)
                                    or not 1<=len(support)<=min(8,(data['target_distance']-1)//2)):
                                break
                            if (any(type(i) is not int or not 0<=i<model['n'] for i in support)
                                    or support!=sorted(set(support))):
                                continue
                            if upper is None:
                                upper,_ = absorption_upper(model,side)
                            word = sum(1<<i for i in support)
                            dual = separator(word,upper,model['n'])
                            if not dual:
                                continue
                            cert = {'schema':SCHEMA,'normalized_seed_sha256':digest(data),
                                    'P':data['P'],'target_distance':data['target_distance'],
                                    'family':'full_half','side':side,'support':support,
                                    'separator':hex(dual),'provenance':{'source_root':root}}
                            # Root files are hints here. Regenerate physical
                            # matrices and independently certify this witness.
                            try:
                                verify(data,cert)
                            except ValueError:
                                continue
                            return cert
                except (OSError,ValueError,json.JSONDecodeError):
                    # The normal Okada proof path handles missing/corrupt roots.
                    continue
    return None
