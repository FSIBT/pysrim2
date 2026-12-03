from srim.core.layer import Layer
from srim.core.target import Target


def test_init_simple():
    layer1 = Layer.from_formula("Ni99Fe1", density=1.0, thickness_nm=0.1)
    layer2 = Layer.from_formula("Au", density=1.0, thickness_nm=0.2)
    target = Target([layer1, layer2])
    assert target.width == 3.0
