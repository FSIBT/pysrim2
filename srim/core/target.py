from ..spec import nm_to_A


class Target:
    """Target that Ion Impacts

    Parameters
    ----------
    layers : list
        list of :class:`srim.core.layer.Layer` to construct Target

    Examples
    --------
    Lets construct a SiC target. While only one layer is shown an
    arbitrary number of them can be used.

    >>> Target([Layer({
        'Si': {
           'stoich': 0.5,
           'displacement_eV': 35.0, # Displacement Energy [eV]
           'lattice_eV': 0.0,
           'surface_eV': 3.0
        },
        'C': {
           'stoich': 0.5,
           'displacement_eV': 20.0, # Displacement Energy [eV]
           'lattice_eV': 0.0,
           'surface_eV': 3.0
    }, density=3.21, thickness_nm=1000.0)])
    """

    def __init__(self, layers):
        self.layers = layers

    @property
    def width(self):
        """total width of target (sum of layers)"""
        return sum(nm_to_A(layer.thickness_nm) for layer in self.layers)
