import json
from pathlib import Path

import pytest

import srim
from srim import cli
from srim.installer import skill, steps
from srim.installer.steps import Step
from srim.installer.vb5 import Vb5SetupError
from srim.installer.wine import WineStatus


@pytest.fixture(autouse=True)
def no_installed_skill(monkeypatch, tmp_path_factory):
    """The doctor reports the agent skill in the home folder and the working directory: a
    test must not depend on whether the person running it has the skill installed."""
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setattr(Path, "home", lambda: home)
    targets = skill.skill_targets
    monkeypatch.setattr(
        skill, "skill_targets", lambda agent, scope, cwd: targets(agent, scope, home / "project")
    )


class Recorder:
    def __init__(self):
        self.ran = []
        self.done = set()

    def step(self, name, admin=False, requires=(), cmds=("cmd one", "cmd two")):
        def run():
            self.ran.append(name)
            self.done.add(name)

        return Step(
            name,
            f"summary of {name}",
            lambda: name in self.done,
            lambda: list(cmds),
            run,
            needs_admin=admin,
            requires=requires,
        )


@pytest.fixture
def rec(monkeypatch):
    monkeypatch.setattr(steps, "_REGISTRY", {})
    r = Recorder()
    steps.register("srim", lambda: r.step("srim"))
    steps.register(
        "wine",
        lambda: [r.step("wine-packages", admin=True), r.step("wine", requires=("wine-packages",))],
    )
    monkeypatch.setattr(steps, "current_platform", lambda: "linux")
    monkeypatch.setattr(steps, "container_runtime", lambda: None)
    monkeypatch.setattr(steps, "wine_status", lambda: WineStatus(None, None, None, None, False))
    return r


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert srim.__version__ in capsys.readouterr().out


def test_dry_run_lists_commands_and_runs_nothing(rec, capsys):
    assert cli.main(["install", "wine", "srim", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert rec.ran == []
    assert "[do] wine-packages: summary of wine-packages" in out
    assert "    cmd one" in out
    assert "[do] srim:" in out
    assert out.count(srim.installer.srim_install.NOTICE) == 1


def test_rerun_prints_only_ok_lines(rec, capsys):
    rec.done.update({"srim", "wine-packages", "wine"})
    assert cli.main(["install", "wine", "srim"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        "[ok] wine-packages: already installed",
        "[ok] wine: already installed",
        "[ok] srim: already installed",
    ]


def test_admin_step_skipped_without_yes(rec, capsys):
    assert cli.main(["install", "wine", "srim"]) == 3
    out = capsys.readouterr().out
    assert "[skip] wine-packages: needs admin rights — rerun with --yes or run:" in out
    assert "    cmd two" in out
    assert "[skip] wine: waiting for wine-packages" in out
    assert rec.ran == ["srim"]


def test_yes_runs_admin_step(rec, capsys):
    assert cli.main(["install", "wine", "--yes"]) == 0
    assert rec.ran == ["wine-packages", "wine"]


def test_failure_exits_1(rec, capsys):
    from srim.installer.srim_install import SrimInstallError

    def boom():
        raise SrimInstallError("no network")

    steps.register("srim", lambda: Step("srim", "s", lambda: False, lambda: [], boom))
    assert cli.main(["install", "srim"]) == 1
    assert "[fail] srim: no network" in capsys.readouterr().err


def test_unregistered_component(rec, capsys):
    assert cli.main(["install", "image"]) == 1
    assert "component image is not available yet" in capsys.readouterr().err


def test_doctor_json_schema(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("PYSRIM2_SRIM_DIR", str(tmp_path / "srim"))
    monkeypatch.setattr(steps, "current_platform", lambda: "windows")
    assert cli.main(["doctor", "--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert list(data) == ["checks"]
    for check in data["checks"]:
        assert set(check) == {"name", "ok", "detail", "fix"}
        assert isinstance(check["ok"], bool)
    by_name = {c["name"]: c for c in data["checks"]}
    assert by_name["python"]["ok"]
    assert not by_name["trim-exe"]["ok"]
    assert by_name["trim-exe"]["fix"]


def test_doctor_all_ok(monkeypatch, tmp_path, capsys):
    root = tmp_path / "srim"
    (root / "Data").mkdir(parents=True)
    (root / "TRIM.exe").write_text("x")
    (root / "Data" / "LEGAL.rtf").write_text("x")
    monkeypatch.setenv("PYSRIM2_SRIM_DIR", str(root))
    monkeypatch.setattr(steps, "current_platform", lambda: "windows")
    monkeypatch.setattr(cli, "vb5_ready", lambda directory: True)
    assert cli.main(["doctor"]) == 0
    assert "[!!]" not in capsys.readouterr().out


@pytest.mark.parametrize(
    ("answer", "code", "ran"), [("y", 0, ["wine-packages", "wine"]), ("n", 3, [])]
)
def test_interactive_confirmation(rec, monkeypatch, capsys, answer, code, ran):
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": answer)
    assert cli.main(["install", "wine"]) == code
    out = capsys.readouterr().out
    assert "[ask] wine-packages: needs admin rights — run these commands? [y/N]" in out
    assert ("[skip] wine-packages" in out) == (answer == "n")
    assert rec.ran == ran


def test_subprocess_error_is_reported(rec, capsys):
    import subprocess

    def boom():
        raise subprocess.TimeoutExpired("cmd", 1)

    steps.register("srim", lambda: Step("srim", "s", lambda: False, lambda: [], boom))
    assert cli.main(["install", "srim"]) == 1
    assert "[fail] srim:" in capsys.readouterr().err


def _interactive(monkeypatch, answer):
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", answer)


def test_do_line_printed_after_yes_answer(rec, monkeypatch, capsys):
    _interactive(monkeypatch, lambda prompt="": "y")
    assert cli.main(["install", "wine"]) == 0
    assert "[do] wine-packages: summary of wine-packages" in capsys.readouterr().out


def test_keyboard_interrupt_at_prompt_cancels(rec, monkeypatch, capsys):
    def interrupt(prompt=""):
        raise KeyboardInterrupt

    _interactive(monkeypatch, interrupt)
    assert cli.main(["install", "wine"]) == 130
    captured = capsys.readouterr()
    assert "[skip] wine-packages: cancelled" in captured.out
    assert "Traceback" not in captured.err
    assert rec.ran == []


def test_keyboard_interrupt_during_step_exits_130(rec, capsys):
    def boom():
        raise KeyboardInterrupt

    steps.register("srim", lambda: Step("srim", "s", lambda: False, lambda: [], boom))
    assert cli.main(["install", "srim"]) == 130
    captured = capsys.readouterr()
    assert "[skip] srim: cancelled" in captured.out
    assert "Traceback" not in captured.err


def test_value_error_is_an_install_error(rec, capsys):
    def boom():
        raise ValueError("No closing quotation")

    steps.register("srim", lambda: Step("srim", "s", lambda: False, lambda: [], boom))
    assert cli.main(["install", "srim"]) == 1
    assert "[fail] srim: No closing quotation" in capsys.readouterr().err


def test_comment_only_commands_are_not_offered(rec, monkeypatch, capsys):
    hint = "# unknown distribution: install wine, see https://example.org"
    steps.register(
        "srim",
        lambda: Step(
            "srim",
            "s",
            lambda: False,
            lambda: [hint],
            lambda: rec.ran.append("srim"),
            needs_admin=True,
        ),
    )
    _interactive(monkeypatch, lambda prompt="": pytest.fail("must not prompt"))
    assert cli.main(["install", "srim", "--yes"]) == 3
    out = capsys.readouterr().out
    assert "[skip] srim:" in out
    assert "https://example.org" in out
    assert "[ask]" not in out
    assert rec.ran == []


def _doctor_names(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("PYSRIM2_SRIM_DIR", str(tmp_path / "srim"))
    monkeypatch.setattr(steps, "current_platform", lambda: "macos")
    cli.main(["doctor", "--json"])
    return {c["name"]: c for c in json.loads(capsys.readouterr().out)["checks"]}


def test_doctor_runtime_and_image_present(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli.container, "find_runtime", lambda: "podman")
    monkeypatch.setattr(cli.container, "image_present", lambda rt, tag: True)
    checks = _doctor_names(monkeypatch, tmp_path, capsys)
    assert checks["container-runtime"]["ok"]
    assert checks["image"]["ok"]


def test_doctor_image_missing_shows_pull_command(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli.container, "find_runtime", lambda: "podman")
    monkeypatch.setattr(cli.container, "image_present", lambda rt, tag: False)
    checks = _doctor_names(monkeypatch, tmp_path, capsys)
    assert not checks["image"]["ok"]
    assert "podman pull --platform linux/amd64 ghcr.io/fsibt/pysrim2:" in checks["image"]["fix"]


def test_doctor_runtime_installed_but_stopped(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli.container, "find_runtime", lambda: None)
    monkeypatch.setattr(cli.container, "installed_runtimes", lambda: ["podman"])
    checks = _doctor_names(monkeypatch, tmp_path, capsys)
    assert "installed but not running" in checks["container-runtime"]["detail"]
    assert "podman machine start" in checks["container-runtime"]["fix"]
    assert "image" not in checks


def test_doctor_no_runtime(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli.container, "find_runtime", lambda: None)
    monkeypatch.setattr(cli.container, "installed_runtimes", lambda: [])
    checks = _doctor_names(monkeypatch, tmp_path, capsys)
    assert checks["container-runtime"]["fix"] == "run: pysrim2 install runtime"


def test_image_waits_for_runtime_not_failed(rec, monkeypatch, capsys):
    from srim.installer import container

    monkeypatch.setattr(container, "find_runtime", lambda: None)
    steps.register(
        "runtime",
        lambda: Step("runtime", "r", lambda: False, lambda: ["x"], lambda: None, needs_admin=True),
    )
    steps.register(
        "image",
        lambda: Step(
            "image",
            "i",
            lambda: False,
            lambda: ["y"],
            lambda: rec.ran.append("image"),
            requires=("runtime",),
        ),
    )
    assert cli.main(["install", "runtime", "image"]) == 3
    out = capsys.readouterr().out
    assert "[skip] image: waiting for runtime" in out
    assert rec.ran == []


def _linux_doctor(monkeypatch, tmp_path, capsys, commands):
    from srim.installer.wine import WineStatus

    monkeypatch.setenv("PYSRIM2_SRIM_DIR", str(tmp_path / "srim"))
    monkeypatch.setattr(steps, "current_platform", lambda: "linux")
    monkeypatch.setattr(cli, "wine_status", lambda: WineStatus(None, None, None, None, False))
    monkeypatch.setattr(cli, "distro_wine_commands", lambda: commands)
    monkeypatch.setattr(steps, "container_runtime", lambda: None)
    cli.main(["doctor", "--json"])
    return {c["name"]: c for c in json.loads(capsys.readouterr().out)["checks"]}


def test_doctor_unknown_distro_does_not_say_install_wine(monkeypatch, tmp_path, capsys):
    checks = _linux_doctor(monkeypatch, tmp_path, capsys, [])
    for name in ("wine", "extractor"):
        assert checks[name]["fix"] == (
            "install wine (32-bit support) with your package manager, "
            "see https://wiki.winehq.org/Download"
        )
        assert "pysrim2 install wine" not in checks[name]["fix"]


def test_doctor_known_distro_suggests_install_wine(monkeypatch, tmp_path, capsys):
    checks = _linux_doctor(monkeypatch, tmp_path, capsys, ["sudo zypper install wine"])
    assert checks["wine"]["fix"] == "run: pysrim2 install wine"


def test_progress_lines_are_printed_while_a_step_runs(rec, capsys):
    def run(progress):
        progress("  - first sub-step…")

    steps.register(
        "srim", lambda: Step("srim", "s", lambda: False, lambda: [], run, wants_progress=True)
    )
    assert cli.main(["install", "srim"]) == 0
    assert "  - first sub-step…" in capsys.readouterr().out


def test_success_prints_completion_line(rec, capsys):
    assert cli.main(["install", "wine", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "[ok] wine-packages: installed" in out
    assert "[ok] wine: installed" in out


def test_srim_completion_line_names_the_path(rec, monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("PYSRIM2_SRIM_DIR", str(tmp_path / "srim"))
    assert cli.main(["install", "srim", "--yes"]) == 0
    assert f"[ok] srim: installed in {tmp_path / 'srim'}" in capsys.readouterr().out


def test_failure_prints_no_completion_line(rec, capsys):
    def boom():
        raise ValueError("nope")

    steps.register("srim", lambda: Step("srim", "s", lambda: False, lambda: [], boom))
    assert cli.main(["install", "srim"]) == 1
    assert "installed" not in capsys.readouterr().out


def test_doctor_prefix_fix_on_unknown_distro_without_wine(monkeypatch, tmp_path, capsys):
    checks = _linux_doctor(monkeypatch, tmp_path, capsys, [])
    assert "pysrim2 install wine" not in checks["wine-prefix"]["fix"]
    assert "wiki.winehq.org" in checks["wine-prefix"]["fix"]


@pytest.mark.parametrize(
    "make",
    [
        lambda: cli.container.ContainerError("podman pull failed"),
        lambda: Vb5SetupError("regsvr32 failed"),
    ],
    ids=["container", "vb5"],
)
def test_container_and_vb5_errors_are_reported_without_traceback(rec, capsys, make):
    def boom():
        raise make()

    steps.register("srim", lambda: Step("srim", "s", lambda: False, lambda: [], boom))
    assert cli.main(["install", "srim"]) == 1
    assert "[fail] srim:" in capsys.readouterr().err


def test_doctor_windows_checks_vb5(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("PYSRIM2_SRIM_DIR", str(tmp_path / "srim"))
    monkeypatch.setattr(steps, "current_platform", lambda: "windows")
    monkeypatch.setattr(cli, "vb5_ready", lambda directory: False)
    cli.main(["doctor", "--json"])
    checks = {c["name"]: c for c in json.loads(capsys.readouterr().out)["checks"]}
    assert not checks["vb5"]["ok"]
    assert checks["vb5"]["fix"] == "run: pysrim2 install vb5 (run from an elevated terminal)"


def test_doctor_macos_with_image_passes(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("PYSRIM2_SRIM_DIR", str(tmp_path / "srim"))
    monkeypatch.setattr(steps, "current_platform", lambda: "macos")
    monkeypatch.setattr(cli.container, "find_runtime", lambda: "podman")
    monkeypatch.setattr(cli.container, "image_present", lambda rt, tag: True)
    assert cli.main(["doctor", "--json"]) == 0
    checks = {c["name"]: c for c in json.loads(capsys.readouterr().out)["checks"]}
    assert checks["trim-exe"]["ok"]
    assert checks["trim-exe"]["detail"] == "not needed (container route)"
    assert checks["image"]["ok"]


def test_doctor_linux_podman_without_wine_passes(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("PYSRIM2_SRIM_DIR", str(tmp_path / "srim"))
    monkeypatch.setattr(steps, "current_platform", lambda: "linux")
    monkeypatch.setattr(cli, "wine_status", lambda: WineStatus(None, None, None, None, False))
    monkeypatch.setattr(cli.container, "find_runtime", lambda: "podman")
    monkeypatch.setattr(cli.container, "image_present", lambda rt, tag: True)
    assert cli.main(["doctor", "--json"]) == 0
    checks = {c["name"]: c for c in json.loads(capsys.readouterr().out)["checks"]}
    assert checks["wine"]["detail"] == "not needed (container route)"
    assert checks["wine-prefix"]["ok"]
    assert checks["container-runtime"]["ok"]


def _route_checks(monkeypatch, tmp_path, system, route, status=None, runtime=None):
    monkeypatch.setenv("PYSRIM2_SRIM_DIR", str(tmp_path / "srim"))
    monkeypatch.setattr(steps, "current_platform", lambda: system)
    status = status or WineStatus(None, None, None, None, False)
    monkeypatch.setattr(cli, "wine_status", lambda: status)
    monkeypatch.setattr(cli.container, "find_runtime", lambda: runtime)
    monkeypatch.setattr(cli.container, "image_present", lambda rt, tag: True)
    return {c["name"]: c for c in cli.collect_checks(route)}


def test_doctor_container_route_on_linux_with_wine(monkeypatch, tmp_path):
    wine = WineStatus("/usr/bin/wine", "7z", "wt", "curl", True)
    checks = _route_checks(monkeypatch, tmp_path, "linux", "container", wine, "podman")
    assert checks["srim-dir"]["detail"] == "not needed (container route)"
    assert checks["wine"]["detail"] == "not needed (container route)"
    assert checks["wine-prefix"]["ok"]
    assert checks["container-runtime"]["ok"]
    assert checks["image"]["ok"]


def test_doctor_wine_route_on_macos_checks_wine(monkeypatch, tmp_path):
    wine = WineStatus(None, None, None, None, False)
    checks = _route_checks(monkeypatch, tmp_path, "macos", "wine", wine)
    assert not checks["wine"]["ok"]
    assert not checks["srim-dir"]["ok"]
    assert "image" not in checks


def test_doctor_native_route_on_windows_checks_vb5_only(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "vb5_ready", lambda directory: False)
    checks = _route_checks(monkeypatch, tmp_path, "windows", "native")
    assert not checks["vb5"]["ok"]
    assert "wine" not in checks
    assert "container-runtime" not in checks


def test_doctor_unknown_route_is_an_error(monkeypatch, tmp_path):
    with pytest.raises(ValueError):
        _route_checks(monkeypatch, tmp_path, "linux", "vm")


def test_install_with_a_skipped_admin_step_exits_3(rec, capsys):
    assert cli.main(["install", "wine"]) == 3
    assert "[skip] wine-packages" in capsys.readouterr().out


def test_mcp_without_its_extra_exits_2(monkeypatch, capsys):
    monkeypatch.setattr(cli.mcp_pkg, "mcp_available", lambda: False)
    assert cli.main(["mcp"]) == 2


def test_app_without_its_extra_exits_2(monkeypatch, capsys):
    monkeypatch.setattr(cli.app_install, "app_supported", lambda: True)
    monkeypatch.setattr(cli.app_install, "app_available", lambda: False)
    assert cli.main(["app"]) == 2
    assert "pysrim2 install app" in capsys.readouterr().err


def test_app_on_an_unsupported_python_exits_2(monkeypatch, capsys):
    monkeypatch.setattr(cli.app_install, "app_supported", lambda: False)
    assert cli.main(["app"]) == 2


def test_doctor_says_that_tmp_srim_is_no_longer_used(monkeypatch, tmp_path, capsys):
    legacy = tmp_path / "legacy"
    legacy.mkdir()
    (legacy / "TRIM.exe").write_text("x")
    monkeypatch.setattr("srim.paths.LEGACY_SRIM_DIR", legacy)
    monkeypatch.delenv("PYSRIM2_SRIM_DIR", raising=False)
    monkeypatch.setenv("PYSRIM2_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(steps, "current_platform", lambda: "windows")
    assert cli.main(["doctor"]) == 1
    out = capsys.readouterr().out
    assert (
        f"SRIM in {legacy} is no longer used; set PYSRIM2_SRIM_DIR={legacy} to keep using it" in out
    )


def test_the_test_runner_lives_outside_the_cli():
    from srim import _testing_runner

    assert not hasattr(cli, "_runner_from_env")
    assert not hasattr(cli, "SCAN_RUNNER_VAR")
    assert callable(_testing_runner.runner_from_env)
    assert _testing_runner.SCAN_RUNNER_VAR == "PYSRIM2_SCAN_RUNNER"


def test_doctor_has_no_tmp_srim_hint_when_a_srim_is_found(monkeypatch, tmp_path, capsys):
    legacy = tmp_path / "legacy"
    legacy.mkdir()
    (legacy / "TRIM.exe").write_text("x")
    monkeypatch.setattr("srim.paths.LEGACY_SRIM_DIR", legacy)
    root = tmp_path / "srim"
    root.mkdir()
    (root / "TRIM.exe").write_text("x")
    monkeypatch.setenv("PYSRIM2_SRIM_DIR", str(root))
    monkeypatch.setattr(steps, "current_platform", lambda: "windows")
    cli.main(["doctor"])
    assert "no longer used" not in capsys.readouterr().out
