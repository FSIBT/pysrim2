import os
import shutil
import subprocess

import pytest

from srim.core.ion import Ion
from srim.core.layer import Layer
from srim.core.target import Target
from srim.output import SRResults
from srim.srim import SR, TRIM, SRIMRunError, TRIMSettings, _launch_command

TESTDATA_DIRECTORY = "test_files"


def hide_wine(monkeypatch):
    """Take the native (Windows) path even where wine is installed."""
    which = shutil.which
    monkeypatch.setattr(
        shutil, "which", lambda name, *a, **k: None if name == "wine" else which(name, *a, **k)
    )


def test_launch_command_uses_wine_when_available(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda n: "/usr/bin/wine" if n == "wine" else None)
    assert _launch_command("TRIM.exe") == ["wine", os.path.join(".", "TRIM.exe")]


def test_launch_command_native_without_wine(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda n: None)
    assert _launch_command("TRIM.exe") == [os.path.join(".", "TRIM.exe")]


def test_launch_command_never_uses_xvfb_run(monkeypatch):
    found = {"wine": "/usr/bin/wine", "xvfb-run": "/usr/bin/xvfb-run"}
    monkeypatch.setattr("shutil.which", lambda n: found.get(n))
    assert _launch_command("TRIM.exe") == ["wine", os.path.join(".", "TRIM.exe")]


@pytest.mark.parametrize("ranges,sputtered", [(0, 0), (0, 1), (1, 0), (1, 1)])
def test_trim_sputtered_output_independent_of_ranges(tmp_path, monkeypatch, ranges, sputtered):
    ion = Ion("Ni", energy_keV=1000)
    target = Target([Layer.from_formula("Ni", 8.9, thickness_nm=100)])
    trim = TRIM(target, ion, ranges=ranges, sputtered=sputtered)

    assert trim.settings.ranges == ranges
    assert trim.settings.sputtered == sputtered

    monkeypatch.chdir(tmp_path)
    trim._write_input_files()
    lines = (tmp_path / "TRIM.IN").read_bytes().decode("utf-8").splitlines()
    header_index = next(i for i, line in enumerate(lines) if line.startswith("Diskfiles"))
    assert lines[header_index + 1].split() == [str(ranges), "0", "0", str(sputtered), "0", "0"]


def test_trim_sputtered_default():
    assert TRIMSettings().sputtered == 0


@pytest.mark.parametrize("sputtered", [-1, 2])
def test_trim_sputtered_invalid(sputtered):
    with pytest.raises(ValueError):
        TRIMSettings(sputtered=sputtered)


def test_simple_trim_init():
    ion = Ion("Ni", energy_keV=1000)

    layer = Layer.from_formula("Ni", 8.9, thickness_nm=100)
    target = Target([layer])

    trim = TRIM(target, ion)


def test_trim_settings_autosave_accepts_positive_intervals():
    settings = TRIMSettings(autosave=5)

    assert settings.autosave == 5


def test_trim_settings_autosave_rejects_negative_intervals():
    with pytest.raises(ValueError):
        TRIMSettings(autosave=-1)


def test_simple_srim_init():
    # Construct a Nickel ion
    ion = Ion("Xe", energy_keV=1200000)

    # Construct a layer of nick 20um thick with a displacement energy of 30 eV
    layer = Layer(
        {
            "Si": {
                "stoich": 0.5,
                "displacement_eV": 35.0,  # Displacement Energy
                "lattice_eV": 0.0,
                "surface_eV": 3.0,
            },
            "C": {
                "stoich": 0.5,
                "displacement_eV": 20.0,  # Displacement Energy
                "lattice_eV": 0.0,
                "surface_eV": 3.0,
            },
        },
        density=3.21,
        thickness_nm=1000,
    )

    target = Target([layer])

    srim = SR(layer, ion, output_type=5)

    # resulting file should be equal to
    # test_files/SRIM/SR_OUTPUT.txt


def _fake_sr_module(tmp_path, monkeypatch, name="SR_OUTPUT.txt"):
    """A SRIM directory whose fake SRModule.exe writes the fixture table as ``name``."""
    hide_wine(monkeypatch)
    sr_module = tmp_path / "srim" / "SR Module"
    sr_module.mkdir(parents=True)
    sample = os.path.abspath(os.path.join(TESTDATA_DIRECTORY, "SRIM", "SR_OUTPUT.txt"))
    calls = []

    def fake_run(cmd, **kw):
        calls.append(kw)
        shutil.copy(sample, sr_module / name)

    monkeypatch.setattr(subprocess, "check_call", fake_run)
    monkeypatch.chdir(tmp_path)
    return calls


SIC = Layer.from_formula("SiC", density=3.21, thickness_nm=1000)


@pytest.mark.parametrize(("energy", "line"), [(20, "1.0 33.0"), (1.2e6, "1.0 1200000.0")])
def test_sr_input_asks_for_a_table_up_to_at_least_33_kev(tmp_path, energy, line):
    SR(SIC, Ion("Xe", energy_keV=energy))._write_input_file(str(tmp_path))
    assert (tmp_path / "SR.IN").read_bytes().decode().splitlines()[-1] == line


def test_sr_run_cuts_the_table_at_the_ion_energy(tmp_path, monkeypatch):
    full = SRResults(os.path.join(TESTDATA_DIRECTORY, "SRIM")).df
    _fake_sr_module(tmp_path, monkeypatch)
    results = SR(SIC, Ion("Xe", energy_keV=100000), output_type=5).run(srim_directory="srim")
    assert results.df["energy_keV"].max() == 100e3
    assert results.df.shape == (int((full["energy_keV"] <= 100e3).sum()), 6)
    assert (results.df.to_numpy() == full.to_numpy()[: len(results.df)]).all()


def test_sr_run_reads_the_output_file_it_asked_for(tmp_path, monkeypatch):
    _fake_sr_module(tmp_path, monkeypatch, name="mine.txt")
    results = SR(SIC, Ion("Xe", energy_keV=1200000), output_filename="mine.txt").run(
        srim_directory="srim"
    )
    assert results.df.shape == (159, 6)


def test_sr_run_stops_a_hanging_sr_module(tmp_path, monkeypatch):
    from srim import srim as srim_module

    calls = _fake_sr_module(tmp_path, monkeypatch)

    def hang(cmd, **kw):
        calls.append(kw)
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])

    monkeypatch.setattr(subprocess, "check_call", hang)
    with pytest.raises(SRIMRunError, match=r"SRModule.exe did not finish within 300 s"):
        SR(SIC, Ion("Xe", energy_keV=1200000)).run(srim_directory="srim")
    assert calls[0]["timeout"] == srim_module.SR_TIMEOUT_SECONDS == 300


def test_sr_run_reads_results_from_relative_srim_directory(tmp_path, monkeypatch):
    hide_wine(monkeypatch)  # these fake the native (no wine) launch
    sr_module = tmp_path / "srim" / "SR Module"
    sr_module.mkdir(parents=True)

    layer = Layer(
        {
            "Si": {"stoich": 0.5, "displacement_eV": 35.0, "lattice_eV": 0.0, "surface_eV": 3.0},
            "C": {"stoich": 0.5, "displacement_eV": 20.0, "lattice_eV": 0.0, "surface_eV": 3.0},
        },
        density=3.21,
        thickness_nm=1000,
    )
    ion = Ion("Xe", energy_keV=1200000)
    sr = SR(layer, ion, output_type=5)

    commands = []
    sample = os.path.abspath(os.path.join(TESTDATA_DIRECTORY, "SRIM", "SR_OUTPUT.txt"))

    def fake_run(cmd, **kw):
        commands.append(cmd)
        shutil.copy(
            sample,
            sr_module / "SR_OUTPUT.txt",
        )

    monkeypatch.setattr(subprocess, "check_call", fake_run)
    monkeypatch.chdir(tmp_path)

    results = sr.run(srim_directory="srim")

    assert isinstance(results, SRResults)
    assert len(commands) == 1
    assert os.getcwd() == os.path.realpath(tmp_path)


def test_launch_env_uses_private_prefix_only_with_wine(tmp_path, monkeypatch):
    from srim import srim as srim_module

    monkeypatch.setenv("WINEPREFIX", "/home/user/.wine")
    monkeypatch.setenv("PYSRIM2_WINEPREFIX", str(tmp_path / "wine"))
    before = dict(os.environ)

    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/wine" if name == "wine" else None)
    env = srim_module._launch_env()
    assert env["WINEPREFIX"] == str(tmp_path / "wine")
    assert env["WINEARCH"] == "win32"
    assert env["WINEDEBUG"] == "-all"
    assert dict(os.environ) == before

    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert srim_module._launch_env() == before


def test_trim_run_reads_results_from_relative_srim_directory(tmp_path, monkeypatch):
    hide_wine(monkeypatch)  # these fake the native (no wine) launch
    srim_directory = tmp_path / "srim"
    srim_directory.mkdir()

    layer = Layer(
        {"Si": {"stoich": 1.0, "displacement_eV": 35.0, "lattice_eV": 0.0, "surface_eV": 3.0}},
        density=2.32,
        thickness_nm=1000,
    )
    trim = TRIM(Target([layer]), Ion("Ni", energy_keV=1000), number_ions=1)

    seen = {}
    monkeypatch.setattr(
        subprocess,
        "check_call",
        lambda cmd, **kw: (srim_directory / "RANGE.txt").write_text("new"),
    )
    monkeypatch.setattr(TRIM, "_write_input_files", lambda self, *a, **k: None, raising=False)

    class FakeResults:
        def __init__(self, directory):
            seen["directory"] = directory

    monkeypatch.setattr("srim.srim.Results", FakeResults)
    monkeypatch.chdir(tmp_path)

    trim.run(srim_directory="srim")

    assert os.path.isabs(seen["directory"])
    assert os.path.realpath(seen["directory"]) == os.path.realpath(srim_directory)
    assert os.getcwd() == os.path.realpath(tmp_path)


def _quick_trim():
    layer = Layer.from_formula("Ni", 8.9, thickness_nm=100)
    return TRIM(Target([layer]), Ion("Ni", energy_keV=1000), number_ions=1)


def test_trim_run_removes_stale_output_and_fails_if_none_written(tmp_path, monkeypatch):
    hide_wine(monkeypatch)  # these fake the native (no wine) launch
    (tmp_path / "SRIM Outputs").mkdir()
    for stale in (tmp_path / "RANGE.txt", tmp_path / "SRIM Outputs" / "RANGE_3D.txt"):
        stale.write_text("old")
    seen = {}
    monkeypatch.setattr(
        subprocess,
        "check_call",
        lambda cmd, **kw: seen.update(left=sorted(p.name for p in tmp_path.rglob("*.txt"))),
    )
    monkeypatch.setattr(TRIM, "_write_input_files", lambda self, *a, **k: None, raising=False)

    with pytest.raises(SRIMRunError, match="RANGE.txt"):
        _quick_trim().run(srim_directory=str(tmp_path))

    assert seen["left"] == []


def test_trim_run_removes_stale_event_files_in_both_places(tmp_path, monkeypatch):
    hide_wine(monkeypatch)  # these fake the native (no wine) launch
    (tmp_path / "SRIM Outputs").mkdir()
    names = ("EXYZ.txt", "BACKSCAT.txt", "TRANSMIT.txt", "SPUTTER.txt")
    for name in names:
        (tmp_path / name).write_text("old")
        (tmp_path / "SRIM Outputs" / name).write_text("old")
    seen = {}
    monkeypatch.setattr(
        subprocess,
        "check_call",
        lambda cmd, **kw: seen.update(left=sorted(p.name for p in tmp_path.rglob("*.txt"))),
    )
    monkeypatch.setattr(TRIM, "_write_input_files", lambda self, *a, **k: None, raising=False)

    with pytest.raises(SRIMRunError):
        _quick_trim().run(srim_directory=str(tmp_path))

    assert seen["left"] == []


def test_sr_run_removes_stale_output_and_fails_if_none_written(tmp_path, monkeypatch):
    hide_wine(monkeypatch)  # these fake the native (no wine) launch
    sr_module = tmp_path / "SR Module"
    sr_module.mkdir()
    (sr_module / "SR_OUTPUT.txt").write_text("old")
    monkeypatch.setattr(subprocess, "check_call", lambda cmd, **kw: None)
    layer = Layer.from_formula("Si", 2.33, thickness_nm=100)
    sr = SR(layer, Ion("He", energy_keV=1000))

    with pytest.raises(SRIMRunError, match="SR_OUTPUT.txt"):
        sr.run(srim_directory=str(tmp_path))

    assert not (sr_module / "SR_OUTPUT.txt").exists()


@pytest.mark.parametrize(
    "name", ["/etc/passwd", "../x.txt", "sub/x.txt", "..\\x.txt", "", ".", ".."]
)
def test_sr_output_filename_must_be_plain(name):
    with pytest.raises(ValueError, match="output_filename"):
        SR(
            Layer.from_formula("Si", 2.33, thickness_nm=100),
            Ion("He", energy_keV=1000),
            output_filename=name,
        )


NOISE = "pci id for fd 15: 10de:2882, driver (null)\n"


def _fake_wine(monkeypatch, returncode=0, stderr="", stdout=""):
    import srim.srim as srim_module

    seen = {}
    monkeypatch.setattr(srim_module, "_launch_command", lambda exe: ["wine", exe])

    def fake_run(cmd, **kw):
        seen.update(cmd=cmd, kw=kw)
        kw["stderr"].write(stderr.encode())
        kw["stdout"].write(stdout.encode())
        return subprocess.CompletedProcess(cmd, returncode)

    monkeypatch.setattr(subprocess, "run", fake_run)
    return seen


def test_run_srim_drops_mesa_noise_and_keeps_other_stderr(monkeypatch, capsys):
    from srim.srim import _run_srim

    seen = _fake_wine(monkeypatch, stderr="wine: something odd\n" + NOISE)
    _run_srim("TRIM.exe")
    captured = capsys.readouterr()
    assert captured.err == "wine: something odd\n"
    assert captured.out == ""
    assert seen["kw"]["stderr"] not in (subprocess.PIPE, subprocess.DEVNULL, None)
    assert hasattr(seen["kw"]["stderr"], "fileno")
    assert hasattr(seen["kw"]["stdout"], "fileno")


def test_run_srim_silent_when_only_noise(monkeypatch, capsys):
    from srim.srim import _run_srim

    _fake_wine(monkeypatch, stderr=NOISE)
    _run_srim("TRIM.exe")
    assert capsys.readouterr().err == ""


def test_run_srim_failure_includes_remaining_stderr(monkeypatch, capsys):
    import srim.srim as srim_module
    from srim.srim import _run_srim

    _fake_wine(monkeypatch, returncode=3, stderr="boom happened\n" + NOISE)
    with pytest.raises(subprocess.CalledProcessError) as info:
        _run_srim("TRIM.exe")
    assert isinstance(info.value, srim_module.SRIMProcessError)
    assert info.value.returncode == 3
    assert "boom happened" in str(info.value)
    assert "pci id" not in str(info.value)
    assert capsys.readouterr().err == ""


def test_run_srim_without_wine_is_unchanged(monkeypatch):
    import srim.srim as srim_module

    calls = []
    monkeypatch.setattr(srim_module, "_launch_command", lambda exe: [exe])
    monkeypatch.setattr(subprocess, "check_call", lambda cmd, **kw: calls.append((cmd, kw)))
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("must not capture"))
    srim_module._run_srim("TRIM.exe")
    assert calls[0][0] == ["TRIM.exe"]
    assert "stderr" not in calls[0][1]


def test_run_srim_drops_mesa_noise_on_both_streams(monkeypatch, capsys):
    from srim.srim import _run_srim

    mesa = "MESA-EGL: warning: pci id for fd 5: 1af4:1050, driver (null)\n"
    _fake_wine(monkeypatch, stdout=mesa + "result line\n" + NOISE, stderr=mesa + NOISE)
    _run_srim("TRIM.exe")
    captured = capsys.readouterr()
    assert captured.out == "result line\n"
    assert captured.err == ""


def test_run_srim_sets_the_prefix_headless_first(tmp_path, monkeypatch):
    import srim.srim as srim_module

    prefix = tmp_path / "wine"
    prefix.mkdir()
    (prefix / "user.reg").write_bytes(b"WINE REGISTRY Version 2\n")
    seen = _fake_wine(monkeypatch)
    monkeypatch.setattr(srim_module.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setenv("DISPLAY", ":0")
    srim_module._run_srim("TRIM.exe", prefix=str(prefix))
    assert b'"Graphics"="null"' in (prefix / "user.reg").read_bytes()
    assert seen["kw"]["env"]["WINEPREFIX"] == str(prefix)
    assert "DISPLAY" not in seen["kw"]["env"]


def test_launch_env_quiets_egl_and_mesa(monkeypatch):
    import srim.srim as srim_module

    monkeypatch.delenv("EGL_LOG_LEVEL", raising=False)
    monkeypatch.delenv("LIBGL_DEBUG", raising=False)
    monkeypatch.setattr(srim_module.shutil, "which", lambda name: "/usr/bin/wine")
    env = srim_module._launch_env()
    assert env["EGL_LOG_LEVEL"] == "fatal"
    assert env["LIBGL_DEBUG"] == "quiet"
