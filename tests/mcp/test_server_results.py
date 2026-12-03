"""Every tool through the SDK's in-memory client: the result must pass the output schema (the SDK
validates it against the TypedDict of ``srim.mcp.types``), so a wrong type is a tool error."""

import install_fakes
import pytest

pytest.importorskip("mcp")  # the MCP SDK is an extra: the file is skipped without it

from test_headless_status import n15_backend  # noqa: E402
from test_results import run_folder  # noqa: E402
from test_server import READY, answering, call, home, wait_finished  # noqa: E402,F401

from srim.mcp import server  # noqa: E402
from srim.mcp.headless import HeadlessBackend  # noqa: E402


def ok(srv, name, args=None, **options):
    result = call(srv, name, args, **options)
    assert not result.is_error, (name, result.content)
    assert result.structured_content is not None, name
    return result.structured_content


def test_install_step_returns_a_valid_result(tmp_path, monkeypatch):
    install_fakes.use(
        monkeypatch,
        tmp_path,
        {"srim": [{"name": "fetch", "action": "print", "commands": ["get it"]}]},
    )
    backend = HeadlessBackend(tmp_path, checks=READY, plan_steps=install_fakes.plan)
    srv = server.build_server(tmp_path, headless=backend)
    plan = ok(srv, "install_plan", {"components": ["srim"]})
    assert plan["items"][0]["step"] == "fetch"
    done = ok(
        srv,
        "install_step",
        {"component": "srim"},
        mode="legacy",
        elicitation_callback=answering("accept"),
    )
    assert done["ran"] == ["fetch"]
    assert isinstance(done["log"], list) and "python says hi" in done["log"]
    assert done["failed"] is None and done["interrupted"] is False


def test_the_setup_run_and_lookup_tools_return_valid_results(tmp_path, monkeypatch):
    monkeypatch.setenv("PYSRIM2_SCAN_RUNNER", "tests.app.runners:fixture_runner")
    backend = n15_backend(tmp_path, checks=READY, cores=4)
    srv = server.build_server(tmp_path, headless=backend)
    assert ok(srv, "status")["srim_ready"] is True
    assert ok(srv, "get_setup")["live"] is False
    assert ok(srv, "lookup_element", {"text": "N15"})["symbol"] == "N"
    assert ok(srv, "find_material", {"text": "SiO2"})["items"]
    assert isinstance(ok(srv, "estimate")["seconds"], float)
    ok(srv, "set_values", {"assignments": ["number_ions=100"]})
    ok(srv, "set_section", {"name": "settings", "value": {}})
    ok(srv, "save_setup", {"path": "n15.yaml"})
    ok(srv, "start_run")
    wait_finished(backend)
    state = ok(srv, "run_status")
    assert state["status"] == "finished"
    (row,) = ok(srv, "list_runs")["items"]
    opened = ok(srv, "open_run", {"folder": row["folder"]})
    assert opened["finished"] is True
    ok(srv, "new_setup")
    ok(srv, "open_setup", {"path": "n15.yaml"})
    ok(
        srv,
        "delete_run",
        {"folder": row["folder"]},
        mode="legacy",
        elicitation_callback=answering("accept"),
    )


def test_a_running_run_is_paused_resumed_and_stopped(tmp_path, monkeypatch):
    monkeypatch.setenv("PYSRIM2_SCAN_RUNNER", "tests.app.runners:slow_runner")
    backend = n15_backend(tmp_path, checks=READY, cores=4)
    srv = server.build_server(tmp_path, headless=backend)
    ok(srv, "save_setup", {"path": "n15.yaml"})
    ok(srv, "start_run")
    for action in ("pause", "resume", "stop"):
        assert ok(srv, "control_run", {"action": action})["requested"] == action
    wait_stopped(backend)


def wait_stopped(backend):
    import time

    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if backend.run_status()["status"] in ("stopped", "finished"):
            return
        time.sleep(0.1)
    raise AssertionError("the run did not stop")


def test_the_result_tools_return_valid_results(tmp_path):
    folder = run_folder(tmp_path)
    srv = server.build_server(tmp_path, headless=HeadlessBackend(tmp_path, checks=READY))
    args = {"folder": str(folder)}
    assert ok(srv, "summary", args)["n_ions"] > 0
    assert any(p["available"] for p in ok(srv, "available_plots", args)["items"])
    table = ok(srv, "table", {**args, "key": "range_profile"})
    assert table["columns"] and table["rows"]
    exported = ok(srv, "export", {**args, "format": "csv", "dest": str(tmp_path / "o")})
    assert exported["written"]
