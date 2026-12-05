import pytest

from srim._deprecation import Pysrim2DeprecationWarning
from srim.core.element import Element
from srim.core.material import Material


# Material Init
@pytest.mark.parametrize(
    "elements, check",
    [
        ({Element("Au"): 1.0}, (1.0, 25.0, 0.0, 3.0)),
        ({"Au": 1.0}, (1.0, 25.0, 0.0, 3.0)),
        ({Element("Au"): [1.0]}, (1.0, 25.0, 0.0, 3.0)),
        ({"Au": [1.0]}, (1.0, 25.0, 0.0, 3.0)),
        ({"Au": [1.0, 30.0, 1.0, 1.0]}, (1.0, 30.0, 1.0, 1.0)),
        ({Element("Au"): {"stoich": 1.0}}, (1.0, 25.0, 0.0, 3.0)),
        ({"Au": {"stoich": 1.0}}, (1.0, 25.0, 0.0, 3.0)),
        (
            {"Au": {"stoich": 1.0, "displacement_eV": 30.0, "lattice_eV": 1.0, "surface_eV": 1.0}},
            (1.0, 30.0, 1.0, 1.0),
        ),
    ],
)
def test_init_simple_prenormalized(elements, check):
    element = Element("Au")
    if any(isinstance(v, list) for v in elements.values()):
        with pytest.warns(Pysrim2DeprecationWarning, match="mapping"):
            material = Material(elements, 1.0)
    else:
        material = Material(elements, 1.0)

    assert len(material.elements) == 1
    assert element in material.elements
    assert abs(material.elements[element]["stoich"] - check[0]) < 1e-6
    assert abs(material.elements[element]["displacement_eV"] - check[1]) < 1e-6
    assert abs(material.elements[element]["lattice_eV"] - check[2]) < 1e-6
    assert abs(material.elements[element]["surface_eV"] - check[3]) < 1e-6
    assert material.density == 1.0


def test_init_single_normalize():
    element = Element("Au")
    material = Material({element: 2.0}, 1.0)

    assert len(material.elements) == 1
    assert element in material.elements
    assert abs(material.elements[element]["stoich"] - 1.0) < 1e-6
    assert abs(material.elements[element]["displacement_eV"] - 25.0) < 1e-6
    assert abs(material.elements[element]["lattice_eV"] - 0.0) < 1e-6
    assert abs(material.elements[element]["surface_eV"] - 3.0) < 1e-6
    assert material.density == 1.0


def test_init_single_invalid_stoich_zero():
    with pytest.raises(ValueError):
        Material({"Au": 0.0}, 1.0)


def test_init_single_invalid_frac_negative():
    with pytest.raises(ValueError):
        Material({"Au": -0.1}, 1.0)


def test_init_multiple():
    element1 = Element("Au")
    element2 = Element("Fe")
    material = Material({element1: 0.5, element2: 0.5}, 1.0)

    assert len(material.elements) == 2
    assert element1 in material.elements
    assert abs(material.elements[element1]["stoich"] - 0.5) < 1e-6
    assert element2 in material.elements
    assert abs(material.elements[element2]["stoich"] - 0.5) < 1e-6
    assert material.density == 1.0


def test_init_formula_FeAl():
    element1 = Element("Fe")
    element2 = Element("Al")
    material = Material.from_formula("Fe10.0Al90.0", 1.0)

    assert len(material.elements) == 2
    assert element1 in material.elements
    assert abs(material.elements[element1]["stoich"] - 0.1) < 1e-6
    assert element2 in material.elements
    assert abs(material.elements[element2]["stoich"] - 0.9) < 1e-6
    assert material.density == 1.0


def test_init_formula_FeAl_floats():
    element1 = Element("Fe")
    element2 = Element("Al")
    material = Material.from_formula("Fe0.1Al.9", 1.0)

    assert len(material.elements) == 2
    assert element1 in material.elements
    assert abs(material.elements[element1]["stoich"] - 0.1) < 1e-6
    assert element2 in material.elements
    assert abs(material.elements[element2]["stoich"] - 0.9) < 1e-6
    assert material.density == 1.0


def test_init_invalid_formula_SiSi():
    with pytest.raises(ValueError):
        Material.from_formula("SiSi", 1.0)


# Test equality material
def test_material_equality_equal():
    material1 = Material.from_formula("Fe0.1Al0.9", 1.0)
    material2 = Material({Element("Fe"): 0.1, Element("Al"): 0.9}, 1.0)

    assert material1 == material2


def test_material_equality_not_equal_density():
    element1 = Element("Fe")
    element2 = Element("Al")
    material1 = Material.from_formula("Fe0.1Al0.9", 1.0)
    material2 = Material({element1: 0.1, element2: 0.9}, 2.0)

    assert material1 != material2


def test_material_equality_not_equal_stoich():
    element1 = Element("Fe")
    element2 = Element("Al")
    material1 = Material.from_formula("Fe0.2Al0.8", 1.0)
    material2 = Material({element1: 0.1, element2: 0.9}, 1.0)

    assert material1 != material2


def test_material_equality_not_equal_elements():
    element1 = Element("Fe")
    element2 = Element("Al")
    material1 = Material.from_formula("Sn0.1Al0.9", 1.0)
    material2 = Material({element1: 0.1, element2: 0.9}, 1.0)

    assert material1 != material2


def test_material_equality_not_equal_num_elements():
    element1 = Element("Fe")
    element2 = Element("Al")
    material1 = Material.from_formula("Fe0.2Al0.8Au1.0", 1.0)
    material2 = Material({element1: 0.1, element2: 0.9}, 1.0)

    assert material1 != material2


def test_new_keys_stored():
    m = Material({"Si": {"stoich": 1.0, "displacement_eV": 15}}, 2.33)
    entry = m.elements[Element("Si")]
    assert entry["displacement_eV"] == 15
    assert entry["lattice_eV"] == 0.0
    assert entry["surface_eV"] == 3.0


def test_old_keys_warn_on_read_and_write():
    with pytest.warns(Pysrim2DeprecationWarning, match="displacement_eV"):
        m = Material({"Si": {"stoich": 1.0, "E_d": 15}}, 2.33)
    entry = m.elements[Element("Si")]
    assert entry["displacement_eV"] == 15
    with pytest.warns(Pysrim2DeprecationWarning, match="displacement_eV"):
        assert entry["E_d"] == 15
    with pytest.warns(Pysrim2DeprecationWarning, match="lattice_eV"):
        assert entry.get("lattice") == 0.0
    with pytest.warns(Pysrim2DeprecationWarning, match="surface_eV"):
        assert "surface" in entry
    with pytest.warns(Pysrim2DeprecationWarning, match="displacement_eV"):
        entry["E_d"] = 30
    assert entry["displacement_eV"] == 30
    assert "E_d" not in dict.keys(entry)


def test_old_keys_alias_update_and_ior():
    m = Material({"Si": 1.0}, 2.33)
    entry = m.elements[Element("Si")]
    with pytest.warns(Pysrim2DeprecationWarning, match="displacement_eV"):
        entry.update({"E_d": 30})
    with pytest.warns(Pysrim2DeprecationWarning, match="lattice_eV"):
        entry |= {"lattice": 2}
    assert entry["displacement_eV"] == 30
    assert entry["lattice_eV"] == 2
    assert set(dict.keys(entry)) == {"stoich", "displacement_eV", "lattice_eV", "surface_eV"}
    with pytest.warns(Pysrim2DeprecationWarning, match="displacement_eV"):
        assert entry.pop("E_d") == 30  # pops the new key, and the old name is warned about
    assert "displacement_eV" not in dict.keys(entry)
    with pytest.warns(Pysrim2DeprecationWarning), pytest.raises(KeyError, match="E_d"):
        entry.pop("E_d")  # gone now: the KeyError names the key that was asked for
    with pytest.warns(Pysrim2DeprecationWarning):
        assert entry.pop("E_d", "default") == "default"


def test_list_form_warns():
    with pytest.warns(Pysrim2DeprecationWarning, match="mapping"):
        m = Material({"Si": [1.0, 15, 2, 4]}, 2.33)
    assert m.elements[Element("Si")]["surface_eV"] == 4


def test_from_formula_returns_cls_and_takes_thresholds():
    from srim.core.layer import Layer

    class MyLayer(Layer):
        pass

    layer = MyLayer.from_formula(
        "SiC", 3.2, thickness_nm=10, thresholds={"C": {"displacement_eV": 28}}
    )
    assert type(layer) is MyLayer
    assert layer.elements[Element("C")]["displacement_eV"] == 28
    assert layer.elements[Element("Si")]["displacement_eV"] == 25.0

    class MyMaterial(Material):
        pass

    m = MyMaterial.from_formula("SiC", 3.2, thresholds={"Si": {"surface_eV": 5}})
    assert type(m) is MyMaterial
    assert m.elements[Element("Si")]["surface_eV"] == 5
