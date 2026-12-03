import pytest

from srim import SR, TRIM, Ion, Layer, Pysrim2DeprecationWarning, SRSettings, Target, TRIMSettings


def _target():
    return Target([Layer({"Si": 1.0}, 2.33, thickness_nm=100)])


def test_ion_energy_keV():
    ion = Ion("He", energy_keV=2000)
    assert ion.energy_keV == 2000
    assert ion.mass_amu == ion.mass


def test_ion_positional_energy_is_eV_and_warns():
    with pytest.warns(Pysrim2DeprecationWarning, match="energy_keV"):
        ion = Ion("He", 2e6)
    assert ion.energy_keV == pytest.approx(2000)
    with pytest.warns(Pysrim2DeprecationWarning):
        assert ion.energy == pytest.approx(2e6)


def test_ion_mass_alias_and_positional_mass():
    with pytest.warns(Pysrim2DeprecationWarning, match="mass_amu"):
        assert Ion("He", energy_keV=1000, mass=4.2).mass_amu == 4.2
    with pytest.warns(Pysrim2DeprecationWarning):
        assert Ion("He", 1e6, 4.2).mass_amu == 4.2


def test_ion_needs_one_energy():
    with pytest.raises(TypeError):
        Ion("He")
    with pytest.raises(TypeError):
        Ion("He", 1e6, energy_keV=1000)


def test_layer_thickness_nm_and_width_alias():
    layer = Layer({"Si": 1.0}, 2.33, thickness_nm=100)
    assert layer.thickness_nm == 100
    with pytest.warns(Pysrim2DeprecationWarning, match="thickness_nm"):
        assert layer.width == pytest.approx(1000)
    with pytest.warns(Pysrim2DeprecationWarning):
        old = Layer({"Si": 1.0}, 2.33, 1000)
    assert old.thickness_nm == pytest.approx(100)
    with pytest.warns(Pysrim2DeprecationWarning):
        layer.width = 500
    assert layer.thickness_nm == pytest.approx(50)
    with pytest.raises(TypeError):
        Layer({"Si": 1.0}, 2.33)


def test_layer_from_formula():
    layer = Layer.from_formula("SiC", 3.21, thickness_nm=10, phase=0, name="x")
    assert layer.thickness_nm == 10
    assert layer.name == "x"
    with pytest.warns(Pysrim2DeprecationWarning):
        assert Layer.from_formula("SiC", 3.21, 100).thickness_nm == pytest.approx(10)


def test_settings_renames_and_unknown_keys():
    with pytest.warns(Pysrim2DeprecationWarning, match="angle_deg"):
        assert TRIMSettings(angle_ions=7).angle_deg == 7
    with pytest.raises(TypeError, match="angel_deg.*valid keywords"):
        TRIMSettings(angel_deg=7)
    with pytest.raises(TypeError, match="unknown keyword"):
        TRIM(_target(), Ion("B", energy_keV=20), number_ion=10)
    with pytest.raises(TypeError, match="unknown keyword"):
        SRSettings(energy_minimum=1)
    with pytest.raises(TypeError, match="'a', 'b'"):
        SRSettings(a=1, b=2)
    with pytest.raises(TypeError, match="unknown keyword"):
        SR(_target().layers[0], Ion("B", energy_keV=20), nope=1)


def test_sr_energy_min_alias():
    with pytest.warns(Pysrim2DeprecationWarning, match="energy_min_keV"):
        assert SRSettings(energy_min=2000).energy_min_keV == pytest.approx(2)


def test_trim_in_unchanged(tmp_path):
    new = TRIM(_target(), Ion("B", energy_keV=20), number_ions=10, angle_deg=5, random_seed=1)
    (tmp_path / "new").mkdir()
    new._write_input_files(str(tmp_path / "new"))
    (tmp_path / "old").mkdir()
    with pytest.warns(Pysrim2DeprecationWarning):
        old = TRIM(
            Target([Layer({"Si": 1.0}, 2.33, 1000)]),
            Ion("B", 20e3),
            number_ions=10,
            angle_ions=5,
            random_seed=1,
        )
    old._write_input_files(str(tmp_path / "old"))
    assert (tmp_path / "new" / "TRIM.IN").read_bytes() == (
        tmp_path / "old" / "TRIM.IN"
    ).read_bytes()


def _sr_in(tmp_path, name, **settings):
    directory = tmp_path / name
    directory.mkdir()
    SR(
        Layer.from_formula("Si", 2.33, thickness_nm=100), Ion("He", energy_keV=1000), **settings
    )._write_input_file(str(directory))
    return (directory / "SR.IN").read_bytes()


def test_sr_input_unchanged_by_energy_min_keV(tmp_path):
    default = _sr_in(tmp_path, "default")
    new = _sr_in(tmp_path, "new", energy_min_keV=2)
    with pytest.warns(Pysrim2DeprecationWarning):
        old = _sr_in(tmp_path, "old", energy_min=2000)
    assert new == old
    # 0.14.1 wrote `{energy_min / 1.0e3} {max(energy / 1.0e3, 33.0)}`: "1.0 1000.0" and "2.0 1000.0"
    assert default.decode().splitlines()[-1] == "1.0 1000.0"
    assert new.decode().splitlines()[-1] == "2.0 1000.0"
