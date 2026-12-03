import re
from collections.abc import Mapping

from .._deprecation import warn_renamed
from .element import Element
from .utils import check_input, is_greater_than_zero, is_positive, is_zero_or_one


_OLD_KEYS = {"E_d": "displacement_eV", "lattice": "lattice_eV", "surface": "surface_eV"}
_DEFAULTS = {"displacement_eV": 25.0, "lattice_eV": 0.0, "surface_eV": 3.0}


class _ElementEntry(dict):
    """Properties of one element: ``stoich``, ``displacement_eV``, ``lattice_eV``, ``surface_eV``.

    The old keys ``E_d``, ``lattice`` and ``surface`` still read (with a deprecation warning).
    """

    @staticmethod
    def _alias(key):
        if key in _OLD_KEYS:
            warn_renamed(f"element key {key!r}", repr(_OLD_KEYS[key]), stacklevel=4)
            return _OLD_KEYS[key]
        return key

    def __getitem__(self, key):
        return super().__getitem__(self._alias(key))

    def __setitem__(self, key, value):
        super().__setitem__(self._alias(key), value)

    def __delitem__(self, key):
        super().__delitem__(self._alias(key))

    def __contains__(self, key):
        return super().__contains__(self._alias(key))

    def get(self, key, default=None):
        return super().get(self._alias(key), default)

    def setdefault(self, key, default=None):
        return super().setdefault(self._alias(key), default)

    def pop(self, key, *default):
        try:
            return super().pop(self._alias(key), *default)
        except KeyError:
            raise KeyError(key) from None

    def update(self, *args, **kwargs):
        for key, value in dict(*args, **kwargs).items():
            self[key] = value

    def __ior__(self, other):
        self.update(other)
        return self


class Material:
    """Material Representation"""

    def __init__(self, elements, density, phase=0):
        """Create Material from elements, density, and phase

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
        phase : :obj:`int`
             phase of material (solid = 0, gas = 1). Default solid (0).


        Notes
        -----
        This class is more featureful that `srim.core.layer.Layer`
        would lead you to believe. In general this class will not be
        called by the user.

        Structure of dictionary elements properties:
         - stoich  (required): Stoichiometry of element (fraction)
         - displacement_eV (optional): Displacement energy [eV] default 25.0 eV
         - lattice_eV      (optional): Lattice binding energy [eV] default 0.0 eV
         - surface_eV      (optional): Surface binding energy [eV] default 3.0 eV

        The old keys ``E_d``, ``lattice`` and ``surface`` and the list form still work but are
        deprecated.

        dictionary element properties can be:

        float or int: stoich
          all others take default values for now

        dictionary:
          {'stoich', 'displacement_eV', 'lattice_eV', 'surface_eV'}
          stoich is required all others are optional

        elements list structure (deprecated):
          [stoich, displacement_eV, lattice_eV, surface_eV]
          first element is required all others optional

        For example a single element in elements can be specified as:
          - {'Cu': 1.0}
          - {Element('Cu'): 1.0}
          - {Element('Cu'): [1.0, 25.0]}  (deprecated)
          - {'Cu': {'stoich': 1.0}}
          - {Element('Cu'): {'stoich': 1.0, 'displacement_eV': 25.0, 'lattice_eV': 0.0, 'surface_eV': 3.0}

        All stoichiometries will be normalized to 1.0

        Eventually the materials will have better defaults that come
        from databases.
        """
        self.phase = phase
        self.density = density
        self.elements = {}

        stoich_sum = 0.0
        for element in elements:
            values = elements[element]

            if isinstance(values, Mapping):
                values = dict(values)
                for old_key, new_key in _OLD_KEYS.items():
                    if old_key in values:
                        warn_renamed(f"element key {old_key!r}", repr(new_key), stacklevel=4)
                        values.setdefault(new_key, values.pop(old_key))
                stoich = values["stoich"]
                e_disp = values.get("displacement_eV", 25.0)
                lattice = values.get("lattice_eV", 0.0)
                surface = values.get("surface_eV", 3.0)
            elif isinstance(values, list):
                warn_renamed(
                    "the list form of an element",
                    "a mapping with displacement_eV, lattice_eV and surface_eV",
                    stacklevel=4,
                )
                default_values = [0.0, 25.0, 0.0, 3.0]
                if len(values) == 0 or len(values) > 4:
                    raise ValueError("list must be 0 < length < 5")
                values = values + default_values[len(values) :]
                stoich, e_disp, lattice, surface = values
            elif isinstance(values, (int, float)):
                stoich = values
                e_disp = 25.0
                lattice = 0.0
                surface = 3.0
            else:
                raise ValueError("elements must be of type int, float, list, or dict")

            # Check input
            stoich = check_input(float, is_greater_than_zero, stoich)
            e_disp = check_input(float, is_positive, e_disp)
            lattice = check_input(float, is_positive, lattice)
            surface = check_input(float, is_positive, surface)

            stoich_sum += stoich

            if not isinstance(element, Element):
                element = Element(element)

            self.elements.update(
                {
                    element: _ElementEntry(
                        stoich=stoich,
                        displacement_eV=e_disp,
                        lattice_eV=lattice,
                        surface_eV=surface,
                    )
                }
            )

        # Normalize the Chemical Composisiton to 1.0
        for element in self.elements:
            self.elements[element]["stoich"] /= stoich_sum

    @classmethod
    def from_formula(cls, chemical_formula, density, phase=0, *, thresholds=None):
        """Creation Material from chemical formula string and density

        Parameters
        ----------
        chemical_formula : :obj:`str`
            chemical formula string in specific format
        density : :obj:`float`
            density [g/cm^3] of material
        phase : :obj:`int`, optional
            phase of material (solid = 0, gas = 1). Default solid (0).
        thresholds : :obj:`dict`, optional
            per-element energies keyed by element symbol, e.g.
            ``{"C": {"displacement_eV": 28}}`` (keys ``displacement_eV``, ``lattice_eV``,
            ``surface_eV``)

        Notes
        -----
        Examples of chemical_formula that can be used:
         - SiC
         - CO2
         - AuFe1.5
         - Al10.0Fe90.0

        Chemical Formula will be normalized to 1.0
        """
        elements = cls._apply_thresholds(cls._formula_to_elements(chemical_formula), thresholds)
        return cls(elements, density, phase)

    @staticmethod
    def _apply_thresholds(elements, thresholds):
        """Turn ``{Element: stoich}`` into mapping specs carrying the given thresholds"""
        if not thresholds:
            return elements
        by_symbol = {element.symbol: element for element in elements}
        unknown = set(thresholds) - set(by_symbol)
        if unknown:
            raise ValueError(f"thresholds for elements not in the formula: {sorted(unknown)}")
        result = {}
        for element, stoich in elements.items():
            extra = dict(thresholds.get(element.symbol, {}))
            bad = set(extra) - set(_DEFAULTS)
            if bad:
                raise ValueError(f"unknown threshold keys {sorted(bad)}; use {sorted(_DEFAULTS)}")
            result[element] = {"stoich": stoich, **extra}
        return result

    @staticmethod
    def _formula_to_elements(chemical_formula):
        """Convert chemical formula to elements"""
        single_element = r"([A-Z][a-z]?)([0-9]*(?:\.[0-9]*)?)?"
        elements = {}

        if re.match(rf"^(?:{single_element})+$", chemical_formula):
            matches = re.findall(single_element, chemical_formula)
        else:
            error_str = "chemical formula string {} does not match regex"
            raise ValueError(error_str.format(chemical_formula))

        # Check for errors in stoichiometry
        for symbol, fraction in matches:
            element = Element(symbol)

            if element in elements:
                error_str = "cannot have duplicate elements {} in stoichiometry"
                raise ValueError(error_str.format(element.symbol))

            if fraction == "":
                fraction = 1.0

            elements.update({element: float(fraction)})
        return elements

    @property
    def density(self):
        """Material's density"""
        return self._density

    @density.setter
    def density(self, value):
        self._density = check_input(float, is_positive, value)

    @property
    def phase(self):
        """Material's phase"""
        return self._phase

    @phase.setter
    def phase(self, value):
        self._phase = check_input(int, is_zero_or_one, value)

    @property
    def chemical_formula(self):
        """Material's chemical formula"""
        return " ".join(
            "{} {:1.2f}".format(element.symbol, self.elements[element]["stoich"])
            for element in self.elements
        )

    def __repr__(self):
        material_str = "<Material formula:{} density:{:2.3f}>"
        return material_str.format(self.chemical_formula, self.density)

    def __eq__(self, material):
        if abs(self.density - material.density) > 1e-6:
            return False

        if len(self.elements) != len(material.elements):
            return False

        for element in self.elements:
            if element not in material.elements:
                return False
            for prop in self.elements[element]:
                if abs(self.elements[element][prop] - material.elements[element][prop]) > 1e-6:
                    return False
        return True
