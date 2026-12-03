from .._deprecation import keyword_only, warn_renamed
from ..spec import A_to_nm, nm_to_A
from .material import Material
from .utils import check_input, is_positive


class Layer(Material):
    """Represents a layer in target

    Parameters
    ----------
    elements : :obj:`dict`
        dictionary of elements (:class:`srim.core.elements.Element`, :obj:`str`, or :obj:`int`) with properties
         - ``stoich``  (float, int, required): Stoichiometry of element (fraction)
         - ``displacement_eV`` (float, int, optional): Displacement energy [eV] default 25.0 eV
         - ``lattice_eV`` (float, int, optional): Lattice binding energy [eV] default 0.0 eV
         - ``surface_eV`` (float, int, optional): Surface binding energy [eV] default 3.0 eV
    density : :obj:`float`
       density [g/cm^3] of material
    width : :obj:`float`, optional
       Deprecated: width [Angstroms] of layer; use ``thickness_nm``
    thickness_nm : :obj:`float`
       thickness [nm] of layer (exactly one of ``thickness_nm`` and ``width`` is required)
    phase : :obj:`int`
       phase of material (solid = 0, gas = 1). Default solid (0).
    name : :obj:`str`, optional
       name of the Layer (defaults to the element symbols joined by "+", e.g. ``Si+C``)

    Examples
    --------
    Construct a layer of SiC with experimental values.

    >>> Layer({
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
    }, density=3.21, thickness_nm=1000.0)
    """

    @keyword_only(4, ("phase", "name"))
    def __init__(self, elements, density, width=None, *, thickness_nm=None, phase=0, name=None):
        """Creation of Layer from elements, density, thickness, phase, and
        name"""
        self._thickness_nm = self._resolve_thickness(width, thickness_nm)
        self.name = name
        super().__init__(elements, density, phase)

    @staticmethod
    def _resolve_thickness(width, thickness_nm):
        if width is not None and thickness_nm is not None:
            raise TypeError("Layer() takes thickness_nm or width, not both")
        if width is None and thickness_nm is None:
            raise TypeError("Layer() needs thickness_nm")
        if width is not None:
            warn_renamed("Layer(width=...) in Angstrom", "thickness_nm=", stacklevel=5)
            thickness_nm = A_to_nm(width)
        return check_input(float, is_positive, thickness_nm)

    @classmethod
    @keyword_only(4, ("phase", "name"))
    def from_formula(
        cls,
        chemical_formula,
        density,
        width=None,
        *,
        thickness_nm=None,
        phase=0,
        name=None,
        thresholds=None,
    ):
        """Creation Layer from chemical formula string, density, width, phase, and name

        Parameters
        ----------
        chemical_formula : str
            see :meth:`srim.core.material.Material.from_formula` for
            allowed formulas. Quite flexible.
        density : :obj:`float`
            density [g/cm^3] of material
        width : :obj:`float`, optional
            Deprecated: width [Angstroms] of layer; use ``thickness_nm``
        thickness_nm : :obj:`float`
            thickness [nm] of layer
        phase : :obj:`int`
            phase of material (solid = 0, gas = 1). Default solid (0).
        name : :obj:`str`, optional
            name of the Layer (defaults to ``chemical_formula``, e.g. ``SiC``; unlike
            :class:`Layer`, which joins the element symbols with "+")
        thresholds : :obj:`dict`, optional
            per-element energies keyed by element symbol, e.g.
            ``{"C": {"displacement_eV": 28}}``

        Notes
        -----
            Use ``thresholds`` to set the displacement, lattice or surface energies.
        """
        elements = cls._apply_thresholds(cls._formula_to_elements(chemical_formula), thresholds)
        thickness_nm = cls._resolve_thickness(width, thickness_nm)
        return cls(
            elements, density, thickness_nm=thickness_nm, phase=phase, name=name or chemical_formula
        )

    @property
    def thickness_nm(self):
        """Layer's thickness [nm]"""
        return self._thickness_nm

    @thickness_nm.setter
    def thickness_nm(self, value):
        self._thickness_nm = check_input(float, is_positive, value)

    @property
    def width(self):
        """Deprecated: layer's width [Angstroms]; use ``thickness_nm``"""
        warn_renamed("Layer.width", "Layer.thickness_nm")
        return nm_to_A(self._thickness_nm)

    @width.setter
    def width(self, value):
        warn_renamed("Layer.width", "Layer.thickness_nm")
        self._thickness_nm = check_input(float, is_positive, A_to_nm(value))

    @property
    def name(self):
        """Layer's Name"""
        if self._name:
            return self._name
        return "+".join(element.symbol for element in self.elements)

    @name.setter
    def name(self, value):
        self._name = "" if value is None else str(value)

    def __repr__(self):
        return f"<Layer material:{self.chemical_formula} thickness_nm:{self.thickness_nm}>"
