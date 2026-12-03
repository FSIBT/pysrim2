"""The result shape of every MCP tool, as one ``TypedDict`` each (Qt-free and SDK-free).

``srim.mcp.server`` annotates each tool with its type here, so the SDK publishes it as the tool's
output schema, and ``docs/agents.md`` has the same contract as a table
(``tests/mcp/test_contract.py`` checks that they agree). Every result also has ``mode`` ("app" or
"headless"); ``note`` is added when the backend changed since the last call.

Minor releases may add result keys: a client must ignore the keys it does not know. A key that
is not declared here is not delivered as structured content, so a new key is added here first.
"""

import sys
from typing import Any, Literal, NotRequired

if sys.version_info >= (3, 12):
    from typing import TypedDict
else:  # pydantic (the SDK) wants this one on Python 3.11
    try:
        from typing_extensions import TypedDict
    except ImportError:  # no SDK, so nothing reads the annotations
        from typing import TypedDict

#: the same set as :data:`srim.mcp.backend.STATUSES` (a test keeps them equal)
RunStatus = Literal[
    "not_started", "running", "paused", "finished", "stopped", "failed", "crashed", "unreadable"
]


class Problem(TypedDict):
    text: str
    #: True when the setup cannot run until it is fixed
    blocking: bool


class SetupResult(TypedDict):
    """The setup: also what every tool that edits, opens, saves, undoes or redoes it returns."""

    mode: str
    #: the setup's file (None for a new setup)
    path: str | None
    #: the run.yaml sections, plus ``scan`` (None for a single run)
    setup: dict[str, Any]
    #: the session-only live flag (never saved)
    live: bool
    problems: list[Problem]
    #: True when the setup differs from the last opened or saved one
    modified: bool
    note: NotRequired[str]


class Check(TypedDict):
    name: str
    ok: bool
    detail: str
    fix: str


class RunState(TypedDict):
    folder: str
    status: RunStatus
    points_done: int
    points_total: int
    ions_done: int
    ions_total: int
    errors: list[str]
    elapsed_s: float


class StatusResult(TypedDict):
    mode: str
    version: str
    checks: list[Check]
    srim_ready: bool
    srim_problem: str | None
    #: the setup's file
    setup: str | None
    #: the latest run's state (None when there is none)
    running: RunState | None
    note: NotRequired[str]


class Isotope(TypedDict):
    label: str
    mass_amu: float
    #: in percent
    abundance: float


class ElementResult(TypedDict):
    mode: str
    symbol: str
    z: int
    mass_amu: float
    isotopes: list[Isotope]
    note: NotRequired[str]


class MaterialElement(TypedDict):
    symbol: str
    stoich: float


class Material(TypedDict):
    name: str | None
    formula: str | None
    density_g_cm3: float | None
    elements: list[MaterialElement]
    #: "predefined", "user" or "formula"
    source: str


class MaterialsResult(TypedDict):
    mode: str
    items: list[Material]
    note: NotRequired[str]


class EstimateResult(TypedDict):
    mode: str
    seconds: float
    workers: int
    cores: int
    units: int
    ions: int
    note: NotRequired[str]


class StartRunResult(TypedDict):
    mode: str
    folder: str
    estimate: dict[str, Any]
    note: NotRequired[str]


class RunStateResult(RunState):
    mode: str
    note: NotRequired[str]


class ControlResult(TypedDict):
    mode: str
    folder: str
    #: the action asked for
    requested: str
    note: NotRequired[str]


class RunRow(TypedDict):
    folder: str
    status: RunStatus


class RunsResult(TypedDict):
    mode: str
    items: list[RunRow]
    note: NotRequired[str]


class PointRow(TypedDict):
    index: int
    status: str
    path: str | None
    params: dict[str, Any]


class OpenRunResult(TypedDict):
    mode: str
    folder: str
    finished: bool
    points: list[PointRow]
    note: NotRequired[str]


class DeleteRunResult(TypedDict):
    mode: str
    folder: str
    deleted: bool
    note: NotRequired[str]


class SummaryResult(TypedDict):
    """The implant summary row; a value that is not defined (NaN) is None."""

    mode: str
    n_ions: int
    mean_depth_nm: float | None
    straggle_depth_nm: float | None
    lateral_range_nm: float | None
    lateral_straggle_nm: float | None
    radial_range_nm: float | None
    radial_straggle_nm: float | None
    skewness: float | None
    kurtosis: float | None
    #: True when the per-ion output was read only up to the row cap
    capped: bool
    note: NotRequired[str]


class PlotInfo(TypedDict):
    key: str
    title: str
    available: bool
    #: what the plot needs, when it is not available
    reason: str | None


class PlotsResult(TypedDict):
    mode: str
    items: list[PlotInfo]
    note: NotRequired[str]


class TableResult(TypedDict):
    mode: str
    columns: list[str]
    rows: list[list[Any]]
    #: the number of rows, or None when the table was capped
    total_rows: int | None
    capped: bool
    note: NotRequired[str]


class PlotResult(TypedDict):
    """The details of a plot; the picture itself is the tool's image content."""

    mode: str
    path: str
    #: True when the window shows the plot
    shown: bool
    note: NotRequired[str]


class ExportResult(TypedDict):
    mode: str
    written: list[str]
    note: NotRequired[str]


class InstallRow(TypedDict):
    component: str
    step: str
    description: str
    admin: bool
    commands: list[str]
    done: bool


class InstallPlanResult(TypedDict):
    mode: str
    items: list[InstallRow]
    note: NotRequired[str]


class InstallStepResult(TypedDict):
    mode: str
    component: str
    ran: list[str]
    commands: list[str]
    failed: str | None
    interrupted: bool
    #: the child's output, one non-blank line each
    log: list[str]
    note: NotRequired[str]
