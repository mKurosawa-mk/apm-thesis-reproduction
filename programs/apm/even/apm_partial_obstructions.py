"""Experimental, exact negative-only analysis of a supplied witness prefix."""
import apm_d14_condition_solver as S


def doubled_cover(model, supports, threshold, *, max_kernel_dim=12):
    """Require every verified doubled word to be a stabilizer.

    Reaching an empty affine union proves coverage of all CSS directions.
    Surviving directions have no positive guarantee from this probe.
    """
    css = model['css_space']
    safe = [] if css is None else [css]
    checked = []
    for side in 'XZ':
        if not safe:
            break
        rowspace = S.row_basis(model['B'+side])
        try:
            dependencies = S.pow2_span(S.dependencies(model['B'+side]),max_kernel_dim)
        except RuntimeError:
            return {'status':'UNDECIDED', 'reason':'DEPENDENCY_LIMIT', 'witnesses':checked}
        images = S.doubled_images(model['T'+side+'0'],model['T'+side+'d'],dependencies,rowspace)
        opposite = model['colsB']['Z' if side=='X' else 'X']
        for support in supports[side]:
            if (not 1<=len(support)<=threshold//2 or len(set(support))!=len(support)
                    or any(not 0<=i<model['n'] for i in support)):
                raise ValueError('Invalid doubled witness size or coordinates')
            word = sum(1<<i for i in support)
            if S.matvec(opposite,word):
                raise ValueError('Witness has nonzero base syndrome')
            loci = S.doubled_loci(word,rowspace,images,model['s'])
            safe = S.intersect_union(safe,loci)
            checked.append({'side':side, 'support':list(support),
                            'stabilizer_loci':[[(m,b) for _,m,b in loc.eqs] for loc in loci]})
            if not safe:
                break
    return {'status':'UNDECIDED' if safe else 'PARTIAL_DOUBLED_COVER',
            'threshold':threshold, 'witnesses':checked, 'catalog_complete':False}
