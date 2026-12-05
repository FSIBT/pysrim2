"""The headless backend edits the run setup without a window: values, sections, files, undo."""

import pytest
import yaml

from srim.mcp.backend import BackendError, NeedsApp
from srim.mcp.headless import HeadlessBackend
from srim.spec import RunSpec


def n15_ion():
    return {"symbol": "N", "mass_amu": 15.0001, "energy_keV": 40}


def n15_target():
    return [
        {
            "thickness_nm": 200,
            "density_g_cm3": 2.2,
            "elements": [
                {"symbol": "Si", "stoich": 1},
                {"symbol": "O", "stoich": 2},
            ],
        },
        {
            "thickness_nm": 1000,
            "density_g_cm3": 2.33,
            "elements": [{"symbol": "Si", "stoich": 1}],
        },
    ]


def valid_setup(backend):
    """The N-15 example, set up through the backend (ion first, then the layers)."""
    backend.set_section("ion", n15_ion())
    backend.set_section("target", n15_target())
    return backend


def test_the_n15_example_can_be_set_up(tmp_path):
    b = HeadlessBackend(tmp_path)
    b.set_section("ion", n15_ion())
    b.set_section("target", n15_target())
    setup = b.get_setup()
    assert setup["setup"]["ion"]["energy_keV"] == 40
    assert setup["setup"]["ion"]["symbol"] == "N"
    assert setup["setup"]["scan"] is None
    assert not [p for p in setup["problems"] if p["blocking"]]


def test_a_bad_value_changes_nothing(tmp_path):
    b = valid_setup(HeadlessBackend(tmp_path))
    before = b.get_setup()
    with pytest.raises(BackendError, match="energy_keV"):
        b.set_values(["ion.energy_keV=40", "ion.energy_keV=forty"])
    assert b.get_setup() == before


def test_a_bad_value_in_a_section_is_refused_even_before_the_setup_is_complete(tmp_path):
    b = HeadlessBackend(tmp_path)
    before = b.get_setup()
    with pytest.raises(BackendError, match="energy_keV"):
        b.set_section("ion", {"symbol": "N", "energy_keV": "forty"})
    assert b.get_setup() == before


def test_an_unknown_key_is_refused(tmp_path):
    with pytest.raises(BackendError, match="unknown"):
        HeadlessBackend(tmp_path).set_values(["ion.colour=red"])


def test_a_key_without_a_value_is_refused(tmp_path):
    with pytest.raises(BackendError, match="dotted.key=value"):
        HeadlessBackend(tmp_path).set_values(["ion.energy_keV"])


def test_set_values_changes_a_value_of_a_complete_setup(tmp_path):
    b = valid_setup(HeadlessBackend(tmp_path))
    setup = b.set_values(["ion.energy_keV=30", "target.0.thickness_nm=50"])
    assert setup["setup"]["ion"]["energy_keV"] == 30
    assert setup["setup"]["target"][0]["thickness_nm"] == 50
    assert setup["modified"] is True


def test_set_values_works_on_a_setup_that_is_not_complete_yet(tmp_path):
    b = HeadlessBackend(tmp_path)
    setup = b.set_values(["ion.symbol=N", "ion.energy_keV=40"])
    assert setup["setup"]["ion"]["energy_keV"] == 40
    assert any("layer" in p["text"].lower() for p in setup["problems"])


def test_the_scan_section_is_set_through_the_scan_model(tmp_path):
    b = valid_setup(HeadlessBackend(tmp_path))
    setup = b.set_values(["scan.grid.ion.energy_keV=[20, 40]", "scan.ions=50"])
    scan = setup["setup"]["scan"]
    assert scan["ions"] == 50
    assert scan["grid"] == {"ion.energy_keV": [20, 40]}


def test_set_section_scan_none_makes_a_single_run(tmp_path):
    b = valid_setup(HeadlessBackend(tmp_path))
    b.set_values(["scan.ions=50", "scan.grid.ion.energy_keV=[20, 40]"])
    assert b.set_section("scan", None)["setup"]["scan"] is None


def test_set_section_run_sets_the_run_settings_and_refuses_unknown_keys(tmp_path):
    b = valid_setup(HeadlessBackend(tmp_path))
    setup = b.set_section("run", {"number_ions": 500, "seed": 7})
    assert setup["setup"]["number_ions"] == 500
    assert setup["setup"]["seed"] == 7
    with pytest.raises(BackendError, match="colour"):
        b.set_section("run", {"colour": "red"})


def test_an_unknown_section_is_refused(tmp_path):
    with pytest.raises(BackendError, match="unknown section"):
        HeadlessBackend(tmp_path).set_section("beam_line", {})


def test_relative_paths_and_spaces(tmp_path):
    b = valid_setup(HeadlessBackend(tmp_path))
    b.save_setup("my runs/n15 in sio2.yaml")
    assert (tmp_path / "my runs" / "n15 in sio2.yaml").is_file()
    opened = HeadlessBackend(tmp_path).open_setup("my runs/n15 in sio2.yaml")
    assert opened["path"].endswith("n15 in sio2.yaml")
    assert opened["setup"]["ion"]["energy_keV"] == 40


def test_save_without_a_path_needs_a_path_first(tmp_path):
    with pytest.raises(BackendError, match="path"):
        valid_setup(HeadlessBackend(tmp_path)).save_setup(None)


def test_a_setup_with_a_blocking_problem_is_not_saved(tmp_path):
    b = HeadlessBackend(tmp_path)
    b.set_section("ion", n15_ion())
    with pytest.raises(BackendError):
        b.save_setup("early.yaml")
    assert not (tmp_path / "early.yaml").exists()


def test_would_replace_only_files_from_elsewhere(tmp_path):
    (tmp_path / "theirs.yaml").write_text("x")
    b = HeadlessBackend(tmp_path)
    assert b.would_replace("theirs.yaml") is True
    valid_setup(b)
    b.save_setup("mine.yaml")
    assert b.would_replace("mine.yaml") is False
    assert b.would_replace("never-written.yaml") is False


def test_has_unsaved_changes_follows_the_save(tmp_path):
    b = valid_setup(HeadlessBackend(tmp_path))
    assert b.has_unsaved_changes() is True
    b.save_setup("saved.yaml")
    assert b.has_unsaved_changes() is False
    b.set_values(["ion.energy_keV=30"])
    assert b.has_unsaved_changes() is True


def test_undo_and_redo_need_the_app(tmp_path):
    with pytest.raises(NeedsApp):
        HeadlessBackend(tmp_path).undo()
    with pytest.raises(NeedsApp):
        HeadlessBackend(tmp_path).redo()


def trim_in(spec, folder):
    """The TRIM.IN text a script gets from ``spec``."""
    from srim.srim import TRIM

    folder.mkdir(parents=True, exist_ok=True)
    TRIM.from_spec(spec)._write_input_files(str(folder))
    return (folder / "TRIM.IN").read_text(encoding="latin-1")


def test_a_saved_setup_is_the_scripted_one(tmp_path):
    # the file the backend saves gives the same TRIM.IN as the same setup built in a script
    b = valid_setup(HeadlessBackend(tmp_path))
    b.set_section("run", {"number_ions": 200, "seed": 12345})
    b.save_setup("n15.yaml")
    saved = RunSpec.from_yaml(tmp_path / "n15.yaml")
    scripted = RunSpec.from_dict(
        {
            "version": 1,
            "ion": {"symbol": "N", "mass_amu": 15.0001, "energy_keV": 40.0, "angle_deg": 0.0},
            "number_ions": 200,
            "calculation": 1,
            "seed": 12345,
            "settings": {},
            "target": [
                {
                    "name": "",
                    "thickness_nm": 200.0,
                    "density_g_cm3": 2.2,
                    "phase": 0,
                    "elements": [
                        {"symbol": "Si", "stoich": 1.0},
                        {"symbol": "O", "stoich": 2.0},
                    ],
                },
                {
                    "name": "",
                    "thickness_nm": 1000.0,
                    "density_g_cm3": 2.33,
                    "phase": 0,
                    "elements": [{"symbol": "Si", "stoich": 1.0}],
                },
            ],
        }
    )
    assert trim_in(saved, tmp_path / "from_file") == trim_in(scripted, tmp_path / "scripted")


# --- sections: the run.yaml names, "run" as an alias -----------------------------------------


def test_sections_are_the_run_yaml_names():
    from srim.mcp.headless import RUN_KEYS, SECTIONS

    assert SECTIONS == ("ion", "target", "settings", "beam", "scan")
    assert "live" not in RUN_KEYS


@pytest.mark.parametrize("name", ["ion", "target", "settings", "beam", "scan", "run"])
def test_set_section_round_trips_what_get_setup_returns(tmp_path, name):
    b = valid_setup(HeadlessBackend(tmp_path))
    b.set_section("settings", {"description": "round trip"})
    b.set_section("beam", {"mode": "exact"})
    b.set_section("scan", {"grid": {"ion.energy_keV": [10, 20]}, "ions": 50})
    setup = b.get_setup()["setup"]
    if name == "run":  # the alias takes the top-level scalars, settings and beam
        keys = ("number_ions", "calculation", "seed", "settings", "beam")
        value = {k: setup[k] for k in keys if k in setup}
    else:
        value = setup.get(name)
    b.set_section(name, value)
    assert b.get_setup()["setup"] == setup


@pytest.mark.parametrize("name", ["ion", "target", "settings", "beam", "scan", "run"])
def test_set_section_round_trips_in_a_live_session_and_keeps_it_live(tmp_path, name):
    b = valid_setup(HeadlessBackend(tmp_path))
    b.set_section("settings", {"description": "round trip"})
    b.set_section("beam", {"mode": "exact"})
    b.set_section("run", {"live": True})
    before = b.get_setup()
    assert before["live"] is True
    setup = before["setup"]
    if name == "run":  # the alias takes the top-level scalars, settings and beam
        keys = ("number_ions", "calculation", "seed", "settings", "beam")
        value = {k: setup[k] for k in keys if k in setup}
    else:
        value = setup.get(name)  # a live session has no scan: None
    b.set_section(name, value)
    after = b.get_setup()
    assert after["live"] is True
    assert after["setup"] == setup


def test_a_section_name_that_is_not_one_is_refused_and_lists_the_names(tmp_path):
    b = HeadlessBackend(tmp_path)
    with pytest.raises(BackendError, match="settings"):
        b.set_section("number_ions", 5)


def test_settings_and_beam_sections_set_those_keys(tmp_path):
    b = valid_setup(HeadlessBackend(tmp_path))
    b.set_section("settings", {"description": "mine"})
    assert b.get_setup()["setup"]["settings"] == {"description": "mine"}
    b.set_section("beam", {"mode": "exact"})  # a plain beam has no beam options
    assert "beam" not in b.get_setup()["setup"]
    # with an energy distribution the beam options are part of the setup
    b.set_section("ion", {**n15_ion(), "energy_keV": {"uniform": {"low": 30, "high": 50}}})
    assert b.get_setup()["setup"]["beam"] == {"mode": "exact"}
    b.set_section("beam", {"mode": "exact", "max_bins": 50})
    assert b.get_setup()["setup"]["beam"] == {"mode": "exact", "max_bins": 50}
    b.set_section("beam", None)  # no beam options: the default (exact for calculation 1)
    assert "beam" not in b.get_setup()["setup"]


# --- the live flag is session-only: get_setup()["live"], never in the file ---------------------


def live_session(tmp_path):
    b = valid_setup(HeadlessBackend(tmp_path))
    b.set_section("run", {"live": True})
    return b


def test_live_is_beside_the_setup_not_in_it(tmp_path):
    b = valid_setup(HeadlessBackend(tmp_path))
    got = b.get_setup()
    assert got["live"] is False and "live" not in got["setup"]
    assert live_session(tmp_path).get_setup()["live"] is True


def test_set_section_run_sets_the_live_flag_and_not_the_setup(tmp_path):
    b = valid_setup(HeadlessBackend(tmp_path))
    got = b.set_section("run", {"live": True, "number_ions": 120})
    assert got["live"] is True and "live" not in got["setup"]
    assert got["setup"]["number_ions"] == 120  # the other keys apply as usual
    assert b.set_section("run", {"live": False})["live"] is False


def test_live_must_be_a_bool_and_is_refused_for_a_scan(tmp_path):
    b = valid_setup(HeadlessBackend(tmp_path))
    with pytest.raises(BackendError, match="live"):
        b.set_section("run", {"live": "yes"})
    b.set_section("scan", {"grid": {"ion.energy_keV": [10, 20]}, "ions": 50})
    with pytest.raises(BackendError, match="scan"):
        b.set_section("run", {"live": True})
    assert b.get_setup()["live"] is False


def test_live_is_not_saved_and_a_reopened_file_is_not_live(tmp_path):
    b = live_session(tmp_path)
    b.save_setup("live.yaml")
    assert b.get_setup()["live"] is True  # the session keeps it
    text = (tmp_path / "live.yaml").read_text()
    document = yaml.safe_load(text)
    assert set(document) == {"version", "spec", "provenance"}  # no scan section, no flag
    assert "scan" not in document["spec"] and "live" not in text
    reopened = HeadlessBackend(tmp_path / "again")
    reopened.open_setup(str(tmp_path / "live.yaml"))
    assert reopened.get_setup()["live"] is False


def test_a_014_file_with_the_live_scan_section_opens_live_without_a_scan(tmp_path):
    from srim.app.scan_model import live_scan

    spec = RunSpec.from_dict(
        {"ion": n15_ion(), "target": n15_target(), "number_ions": 200, "seed": 5}
    )
    live_scan(spec).to_yaml(tmp_path / "old.yaml")  # the 0.13/0.14 way to save live
    b = HeadlessBackend(tmp_path)
    b.open_setup(str(tmp_path / "old.yaml"))
    got = b.get_setup()
    assert got["live"] is True and got["setup"]["scan"] is None


def test_an_edit_of_a_value_keeps_the_live_flag(tmp_path):
    b = live_session(tmp_path)
    b.set_values(["number_ions=150"])
    assert b.get_setup()["live"] is True


@pytest.mark.parametrize("value", ["gaussian", 3, [1, 2]])
def test_the_run_alias_refuses_a_beam_that_is_not_a_mapping(tmp_path, value):
    b = valid_setup(HeadlessBackend(tmp_path))
    with pytest.raises(BackendError) as direct:
        b.set_section("beam", value)
    with pytest.raises(BackendError) as alias:
        b.set_section("run", {"beam": value})
    assert str(alias.value) == str(direct.value) == "beam must be a mapping"
    assert "beam" not in b.get_setup()["setup"]
