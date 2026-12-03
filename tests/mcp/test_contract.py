"""The published tool contract: every tool has an output schema, and the table in docs/agents.md
names every tool, parameter and result key."""

import asyncio
import re
from pathlib import Path

import pytest

pytest.importorskip("mcp")  # the MCP SDK is an extra: the file is skipped without it

from mcp import Client  # noqa: E402
from test_headless_status import fake_checks  # noqa: E402

from srim.mcp import server  # noqa: E402
from srim.mcp.headless import HeadlessBackend  # noqa: E402

AGENTS = Path(__file__).resolve().parents[2] / "docs" / "agents.md"
READY = fake_checks({"name": "trim-exe", "ok": True, "detail": "ok", "fix": ""})


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PYSRIM2_HOME", str(tmp_path / "home"))


def listed_tools(tmp_path):
    srv = server.build_server(tmp_path, headless=HeadlessBackend(tmp_path, checks=READY))

    async def go():
        async with Client(srv) as client:
            return (await client.list_tools()).tools

    return asyncio.run(go())


def contract_rows():
    """The contract table of docs/agents.md: ``{tool: (parameters text, result text)}``."""
    rows = {}
    for line in AGENTS.read_text(encoding="utf-8").splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        match = re.fullmatch(r"`(\w+)`", cells[0]) if len(cells) == 3 else None
        if match and line.startswith("|"):
            rows[match.group(1)] = (cells[1], cells[2])
    return rows


def test_every_tool_publishes_an_output_schema(tmp_path):
    tools = listed_tools(tmp_path)
    assert tools
    for tool in tools:
        assert tool.output_schema, tool.name
        assert tool.output_schema.get("properties"), tool.name


def parse_params(text):
    """``{name: required}`` from the table's parameter cell: ```name: type```, with `` = default``
    after the type of an optional parameter; ``(none)`` is no parameters."""
    if text == "(none)":
        return {}
    params = {}
    for token in re.findall(r"`([^`]*)`", text):
        match = re.fullmatch(r"(\w+): (.+?)( = .+)?", token)
        assert match, f"cannot read the parameter {token!r}"
        assert match.group(1) not in params, f"{match.group(1)} is listed twice"
        params[match.group(1)] = match.group(3) is None
    return params


def parse_keys(text):
    keys = re.findall(r"`(\w+)`", text)
    assert len(keys) == len(set(keys)), f"a result key is listed twice in {text!r}"
    return set(keys)


def test_the_contract_table_matches_every_tool_exactly(tmp_path):
    rows = contract_rows()
    for tool in listed_tools(tmp_path):
        params, results = rows[tool.name]
        listed = parse_params(params)
        schema = tool.input_schema.get("properties", {})
        assert set(listed) == set(schema), f"{tool.name}: parameters"
        required = set(tool.input_schema.get("required", []))
        assert {n for n, req in listed.items() if req} == required, f"{tool.name}: required"
        assert parse_keys(results) == set(tool.output_schema["properties"]), (
            f"{tool.name}: result keys"
        )


def test_the_table_parser_is_exact():
    assert parse_params("`point: int = None`, `key: str`") == {"point": False, "key": True}
    assert parse_params("(none)") == {}
    assert parse_keys("`mode`, `points`") == {"mode", "points"}
    assert "point" not in parse_keys("`mode`, `points`")


def test_the_contract_table_names_no_tool_that_does_not_exist(tmp_path):
    assert set(contract_rows()) == {tool.name for tool in listed_tools(tmp_path)}


def test_the_contract_states_that_unknown_keys_are_ignored():
    text = AGENTS.read_text(encoding="utf-8")
    assert "ignore" in text and "unknown key" in text


def test_the_run_status_type_is_the_status_set():
    from typing import get_args

    from srim.mcp.backend import STATUSES
    from srim.mcp.types import RunStatus

    assert get_args(RunStatus) == STATUSES


def test_the_plot_tool_returns_its_details_as_structured_content_too(tmp_path):
    pytest.importorskip("matplotlib")
    from test_results import run_folder

    srv = server.build_server(tmp_path, headless=HeadlessBackend(tmp_path, checks=READY))

    async def go():
        async with Client(srv) as client:
            return await client.call_tool(
                "plot", {"folder": str(run_folder(tmp_path)), "key": "range_profile"}
            )

    result = asyncio.run(go())
    assert not result.is_error
    assert result.structured_content["path"].endswith("range_profile.png")
    assert any(c.type == "image" for c in result.content)
