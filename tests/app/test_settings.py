import json

import pytest

from srim.app.settings import AppSettings, load_settings, save_settings, settings_path


@pytest.mark.parametrize(
    "text", ["", "{", "[]", '{"theme": 3}', '{"route": "vm", "theme": "pink"}']
)
def test_a_broken_settings_file_gives_defaults(tmp_path, text):
    path = tmp_path / "settings.json"
    path.write_text(text)
    assert load_settings(path) == AppSettings()


def test_a_missing_file_gives_defaults(tmp_path):
    assert load_settings(tmp_path / "nope.json") == AppSettings()


def test_good_fields_are_kept_and_unknown_keys_ignored(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"route": "wine", "theme": "light", "future": [1]}))
    assert load_settings(path) == AppSettings(route="wine", theme="light")


def test_one_bad_field_keeps_the_other(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"route": "vm", "theme": "dark"}))
    assert load_settings(path) == AppSettings(route=None, theme="dark")


def test_settings_round_trip(tmp_path):
    path = tmp_path / "app" / "settings.json"
    save_settings(AppSettings(route="container", theme="dark"), path)
    assert load_settings(path) == AppSettings(route="container", theme="dark")


def test_save_leaves_no_temp_files_behind(tmp_path):
    path = tmp_path / "app" / "settings.json"
    save_settings(AppSettings(), path)
    assert [p.name for p in path.parent.iterdir()] == ["settings.json"]


def test_settings_path_is_under_the_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("PYSRIM2_HOME", str(tmp_path))
    assert settings_path() == tmp_path / "app" / "settings.json"


def test_the_rates_and_the_refresh_interval_round_trip(tmp_path):
    path = tmp_path / "app" / "settings.json"
    settings = AppSettings(ions_per_s={"2": 150.5, "1": 2000.0}, refresh_seconds=30)
    save_settings(settings, path)
    assert load_settings(path) == settings


def test_a_file_without_the_new_fields_gives_their_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"route": "wine", "theme": "dark"}))
    loaded = load_settings(path)
    assert loaded.ions_per_s == {}
    assert loaded.refresh_seconds == 5


def test_a_bad_rate_entry_is_dropped_and_the_others_kept(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps(
            {
                "theme": "dark",
                "ions_per_s": {"2": -1, "x": 5, "3": 40.5, "4": True, "5": "fast"},
                "refresh_seconds": 0,
            }
        )
    )
    loaded = load_settings(path)
    assert loaded.ions_per_s == {"3": 40.5}
    assert loaded.refresh_seconds == 5
    assert loaded.theme == "dark"


def test_the_refresh_interval_is_kept_within_one_second_to_an_hour(tmp_path):
    path = tmp_path / "settings.json"
    for value, expected in ((1, 1), (3600, 3600), (3601, 5), (True, 5), (2.5, 5)):
        path.write_text(json.dumps({"refresh_seconds": value}))
        assert load_settings(path).refresh_seconds == expected


@pytest.mark.parametrize("rates", [[1, 2], "2", None])
def test_a_rates_section_of_the_wrong_type_gives_no_rates(tmp_path, rates):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"ions_per_s": rates}))
    assert load_settings(path).ions_per_s == {}


def test_the_agent_limits_round_trip(tmp_path):
    path = tmp_path / "app" / "settings.json"
    settings = AppSettings(agent_max_minutes=90, agent_max_core_fraction=0.75, agent_socket=False)
    save_settings(settings, path)
    assert load_settings(path) == settings


@pytest.mark.parametrize(
    "field, value",
    [
        ("agent_max_minutes", 0),
        ("agent_max_minutes", 10081),
        ("agent_max_minutes", 30.0),
        ("agent_max_minutes", True),
        ("agent_max_core_fraction", 0),
        ("agent_max_core_fraction", 2),
        ("agent_max_core_fraction", -0.5),
        ("agent_max_core_fraction", "half"),
        ("agent_socket", "yes"),
    ],
)
def test_a_bad_agent_limit_gives_its_default_and_keeps_the_others(tmp_path, field, value):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({field: value, "theme": "dark"}))
    loaded = load_settings(path)
    assert getattr(loaded, field) == getattr(AppSettings(), field)
    assert loaded.theme == "dark"


def test_a_saved_file_has_version_1_and_keeps_unknown_keys(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"x": 1, "theme": "dark"}))
    settings = load_settings(path)
    settings.theme = "light"
    save_settings(settings, path)
    data = json.loads(path.read_text())
    assert data["version"] == 1
    assert data["x"] == 1
    assert data["theme"] == "light"


def test_a_newer_settings_file_keeps_its_version_and_unknown_keys(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"version": 2, "future": {"k": 1}, "theme": "dark"}))
    save_settings(load_settings(path), path)
    data = json.loads(path.read_text())
    assert data["version"] == 2
    assert data["future"] == {"k": 1}
    assert data["theme"] == "dark"


def _unreadable(monkeypatch, path):
    """Reading ``path`` fails with PermissionError (a transient failure); other files read."""
    from pathlib import Path

    original = Path.read_text

    def read_text(self, *args, **kwargs):
        if self == path:
            raise PermissionError("locked by a virus scanner")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)


def test_a_read_error_on_save_leaves_a_newer_file_untouched(tmp_path, monkeypatch):
    import pytest

    from srim.app.materials import UserMaterial, save_user_material
    from srim.app.model import new_element
    from srim.app.recent import RecentEntry, add_recent

    future = json.dumps({"version": 3, "future": [1], "x": [{"keep": "me"}]})
    for name, save in {
        "settings.json": lambda p: save_settings(AppSettings(theme="dark"), p),
        "materials.json": lambda p: save_user_material(
            UserMaterial("Glass", 2.2, 0, [new_element("Si")]), p
        ),
        "recent.json": lambda p: add_recent(RecentEntry("/a/run.yaml", "setup", "t"), p),
    }.items():
        path = tmp_path / name
        path.write_text(future)
        _unreadable(monkeypatch, path)
        with pytest.raises(OSError):
            save(path)
        monkeypatch.undo()
        assert path.read_text() == future, name
        assert not [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]
        assert not (tmp_path / "materials.json.bak").exists()


def test_a_read_error_still_loads_as_nothing(tmp_path, monkeypatch):
    from srim.app.materials import load_user_materials
    from srim.app.recent import load_recent

    path = tmp_path / "f.json"
    path.write_text("{}")
    _unreadable(monkeypatch, path)
    assert load_user_materials(path) == [] and load_recent(path) == []
    assert load_settings(path) == AppSettings()
