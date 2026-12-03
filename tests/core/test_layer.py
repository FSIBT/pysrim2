from srim.core.element import Element
from srim.core.layer import Layer


def test_layer_init_simple():
    layer = Layer.from_formula("Ni99Fe1", density=1.0, thickness_nm=0.1, phase=0, name="layer 1")
    assert layer.name == "layer 1"
    assert layer.density == 1.0
    assert layer.thickness_nm == 0.1
    assert layer.phase == 0
    assert len(layer.elements) == 2
    assert Element("Ni") in layer.elements
    assert Element("Fe") in layer.elements


def test_unnamed_layer_is_named_after_its_elements():
    from srim import Layer

    elements = {
        "Si": {"stoich": 0.5, "displacement_eV": 35.0, "lattice_eV": 0.0, "surface_eV": 3.0},
        "C": {"stoich": 0.5, "displacement_eV": 20.0, "lattice_eV": 0.0, "surface_eV": 3.0},
    }
    assert Layer(elements, 3.21, thickness_nm=100).name == "Si+C"
    assert Layer(elements, 3.21, thickness_nm=100, name=None).name == "Si+C"
    assert Layer.from_formula("Au", 19.3, thickness_nm=1).name == "Au"
    assert Layer.from_formula("SiC", 3.21, thickness_nm=1).name == "SiC"
    assert Layer.from_formula("SiC", 3.21, thickness_nm=1, name="film").name == "film"
