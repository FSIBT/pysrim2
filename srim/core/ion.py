from math import sqrt

from .._deprecation import keyword_only, warn_renamed
from ..spec import eV_to_keV, keV_to_eV
from . import units
from .element import Element


class Ion(Element):
    """Representation of ion traveling through medium

    Similar to :class:`srim.core.element.Element` but associates an
    energy with the element.

    Parameters
    ----------
    identifier : :obj:`str`, :obj:`int`
        Symbol, Name, or Atomic Number of ion
    energy : :obj:`float`, optional
        Deprecated: energy [eV] of ion; use ``energy_keV``
    energy_keV : :obj:`float`
        Energy [keV] of ion (exactly one of ``energy_keV`` and ``energy`` is required)
    mass_amu : :obj:`float`, optional
        Mass [amu] of element. Default is most common isotope atomic
        weight
    mass : :obj:`float`, optional
        Deprecated alias of ``mass_amu``

    Examples
    --------
    Constructing a Helium Ion.

    >>> Ion('He', energy_keV=1000)
    "<Ion element:He mass:4.00 energy:1.00e3 keV>"

    >>> Ion('He', energy_keV=1000, mass_amu=4.2)
    "<Ion element:He mass:4.20 energy:1.00e3 keV>"
    """

    @keyword_only(3, ("mass",))
    def __init__(self, identifier, energy=None, *, energy_keV=None, mass_amu=None, mass=None):
        """Initialize Ion"""
        if energy is not None and energy_keV is not None:
            raise TypeError("Ion() takes energy_keV or energy, not both")
        if energy is None and energy_keV is None:
            raise TypeError("Ion() needs energy_keV")
        if energy is not None:
            warn_renamed("Ion(energy=...) in eV", "energy_keV=", stacklevel=4)
            energy_keV = eV_to_keV(energy)
        if mass is not None:
            if mass_amu is not None:
                raise TypeError("Ion() takes mass_amu or mass, not both")
            warn_renamed("Ion(mass=...)", "mass_amu=", stacklevel=4)
            mass_amu = mass
        if energy_keV <= 0.0:
            raise ValueError(f"energy {energy_keV} keV cannot be 0.0 or less")

        self._energy_keV = float(energy_keV)
        super().__init__(identifier, mass_amu)

    def __repr__(self):
        return f"<Ion element:{self.name} mass:{self.mass:2.2f} energy:{self.energy_keV:1.2E} keV>"

    @property
    def energy_keV(self):
        """Ion's energy [keV]"""
        return self._energy_keV

    @property
    def energy(self):
        """Deprecated: ion's energy [eV]; use ``energy_keV``"""
        warn_renamed("Ion.energy", "Ion.energy_keV")
        return keV_to_eV(self._energy_keV)

    @property
    def mass_amu(self):
        """Ion's mass [amu]"""
        return self.mass

    @property
    def velocity(self):
        """Ion's velocity [m/s]"""
        return sqrt(2 * (keV_to_eV(self._energy_keV) * units.eV) / (self.mass * units.amu))
