"""The live views (Textual): the plot, the dashboard and their keys, driven with a pilot on a
synthetic event stream (no SRIM, no workers). Every wait has a timeout."""

import asyncio
import queue
import threading

import pytest

pytest.importorskip("textual")
pytest.importorskip("textual_plotext")

from srim.scan import Scan  # noqa: E402
from srim.scan.events import (  # noqa: E402
    PointFailed,
    PointFinished,
    PointProgress,
    PointQueued,
    PointStarted,
    ScanFinished,
    ScanPaused,
    ScanStarted,
    WorkerStats,
)
from srim.spec import RunSpec  # noqa: E402
from srim.ui.tui.app import DashboardScreen, LogScreen, PlotScreen, ScanApp  # noqa: E402

BASE = RunSpec.from_dict(
    {
        "ion": {"symbol": "B", "energy_keV": 20.0},
        "number_ions": 100,
        "seed": 1,
        "target": [
            {
                "name": "Si",
                "thickness_nm": 100.0,
                "density_g_cm3": 2.33,
                "elements": [{"symbol": "Si", "stoich": 1.0}],
            }
        ],
    }
)
TIMEOUT = 15.0


def scan_of(energies=(10.0, 20.0, 30.0)):
    return Scan(BASE, grid={"ion.energy_keV": list(energies)}, extract=["implant_summary"], seed=7)


def feed_start(events, scan, folder):
    events.put(ScanStarted(len(scan.points()), 2, 7, str(folder), time=0.0))
    for point in scan.points():
        events.put(PointQueued(point.index, point.id))


def feed_result(events, scan, index, value, err=None):
    point = scan.points()[index]
    events.put(PointStarted(index, point.id, 0, 1))
    values = {"mean": value} if err is None else {"mean": value, "mean_err": err}
    events.put(PointFinished(index, point.id, values, 100, 1.0))


async def until(predicate, timeout=TIMEOUT):
    """Wait until ``predicate()`` is true (polling the event loop); fail after ``timeout``."""

    async def poll():
        while not predicate():
            await asyncio.sleep(0.05)

    await asyncio.wait_for(poll(), timeout)


def run(coro):
    return asyncio.run(asyncio.wait_for(coro, 120))


def make_app(scan, tmp_path, view="plot", plot=None, wait=True):
    events = queue.Queue()
    stop, pause = threading.Event(), threading.Event()
    app = ScanApp(scan, events, stop_event=stop, pause_event=pause, view=view, plot=plot, wait=wait)
    return app, events, stop, pause


def test_the_plot_view_draws_the_series_as_the_results_come_in(tmp_path):
    scan = scan_of()
    app, events, _, _ = make_app(scan, tmp_path)
    feed_start(events, scan, tmp_path)
    feed_result(events, scan, 0, 1.0, err=0.5)
    feed_result(events, scan, 2, 3.0)

    async def scenario():
        async with app.run_test(size=(120, 40)) as pilot:
            await until(lambda: isinstance(app.screen, PlotScreen) and app.screen.data.series)
            screen = app.screen
            assert screen.data.y_label == "mean" and screen.data.x_label == "ion.energy_keV"
            assert len(screen.data.series) == 1  # no second parameter: one series
            assert screen.data.series[0].x == (10.0, 30.0)  # the points with a value
            assert screen.data.series[0].err == (0.5, None)
            assert "done 2/3" in screen.status_text and "queued 1" in screen.status_text
            events.put(None)  # the scan ends: the app exits
            await pilot.pause()

    run(scenario())


def test_the_dashboard_lists_every_point_and_sorts_by_a_column(tmp_path):
    scan = scan_of()
    app, events, _, _ = make_app(scan, tmp_path, view="dashboard")
    feed_start(events, scan, tmp_path)
    feed_result(events, scan, 0, 3.0)
    feed_result(events, scan, 1, 1.0)

    async def scenario():
        async with app.run_test(size=(140, 50)) as pilot:
            await until(lambda: isinstance(app.screen, DashboardScreen))
            await until(lambda: app.screen.table.row_count == 3)
            screen = app.screen
            await until(lambda: "value:mean" in screen.column_ids)
            screen.sort_by("value:mean")
            keys = [row.key.value for row in screen.table.ordered_rows]
            assert keys == ["1", "0", "2"]  # numbers first (1.0, 3.0), the missing last
            screen.sort_by("value:mean", reverse=True)
            keys = [row.key.value for row in screen.table.ordered_rows]
            assert keys == ["0", "1", "2"]
            events.put(None)
            await pilot.pause()

    run(scenario())


def test_p_pauses_and_resumes_the_scan(tmp_path):
    scan = scan_of()
    app, events, _, pause = make_app(scan, tmp_path)
    feed_start(events, scan, tmp_path)

    async def scenario():
        async with app.run_test() as pilot:
            await pilot.press("p")
            assert pause.is_set()
            await pilot.press("p")
            assert not pause.is_set()
            events.put(None)
            await pilot.pause()

    run(scenario())


def test_q_stops_the_scan_and_the_app_exits_when_the_scan_ends(tmp_path):
    scan = scan_of()
    app, events, stop, _ = make_app(scan, tmp_path)
    feed_start(events, scan, tmp_path)

    async def scenario():
        async with app.run_test() as pilot:
            await pilot.press("q")
            assert stop.is_set()
            assert "stopping" in app.note
            assert app.return_code is None  # still running: the scan has not ended
            events.put(ScanFinished(n_done=0, n_failed=0, seconds=1.0, stopped=True))
            events.put(None)  # the scan thread is done
            await until(lambda: app.return_code is not None)
        assert app.return_code == 0

    run(scenario())


def test_ctrl_c_stops_the_scan_too(tmp_path):
    scan = scan_of()
    app, events, stop, _ = make_app(scan, tmp_path)
    feed_start(events, scan, tmp_path)

    async def scenario():
        async with app.run_test() as pilot:
            await pilot.press("ctrl+c")
            assert stop.is_set()
            events.put(None)
            await until(lambda: app.return_code is not None)

    run(scenario())


def test_v_switches_between_the_plot_and_the_dashboard(tmp_path):
    scan = scan_of()
    app, events, _, _ = make_app(scan, tmp_path)
    feed_start(events, scan, tmp_path)

    async def scenario():
        async with app.run_test() as pilot:
            await until(lambda: isinstance(app.screen, PlotScreen))
            await pilot.press("v")
            await until(lambda: isinstance(app.screen, DashboardScreen))
            await pilot.press("v")
            await until(lambda: isinstance(app.screen, PlotScreen))
            events.put(None)
            await pilot.pause()

    run(scenario())


def test_l_opens_the_error_log_of_the_last_failed_point(tmp_path):
    scan = scan_of()
    app, events, _, _ = make_app(scan, tmp_path)
    feed_start(events, scan, tmp_path)
    point = scan.points()[1]
    log_dir = tmp_path / "points" / point.id[:16]
    log_dir.mkdir(parents=True)
    (log_dir / "error.log").write_text("attempt 2: SRIM said no\nTraceback here\n")
    events.put(PointFailed(1, point.id, "SRIM said no", 2, final=True))

    async def scenario():
        async with app.run_test() as pilot:
            await until(lambda: app.state.last_failed == 1)
            await pilot.press("l")
            await until(lambda: isinstance(app.screen, LogScreen))
            assert "Traceback here" in app.screen.text
            await pilot.press("escape")
            await until(lambda: not isinstance(app.screen, LogScreen))
            events.put(None)
            await pilot.pause()

    run(scenario())


def test_a_pause_from_the_scan_shows_in_the_status_line(tmp_path):
    scan = scan_of()
    app, events, _, _ = make_app(scan, tmp_path)
    feed_start(events, scan, tmp_path)
    events.put(ScanPaused(True))

    async def scenario():
        async with app.run_test() as pilot:
            await until(lambda: "[paused]" in app.screen.status_text)
            events.put(None)
            await pilot.pause()

    run(scenario())


def open_log(app, pilot, events, scan, tmp_path):
    """Put a failed point with an error.log in place and open its log (``l``)."""
    feed_start(events, scan, tmp_path)
    point = scan.points()[1]
    log_dir = tmp_path / "points" / point.id[:16]
    log_dir.mkdir(parents=True)
    (log_dir / "error.log").write_text("attempt 2: SRIM said no\nTraceback here\n")
    events.put(PointFailed(1, point.id, "SRIM said no", 2, final=True))


def test_keys_do_not_leak_through_the_log_modal(tmp_path):
    scan = scan_of()
    app, events, stop, pause = make_app(scan, tmp_path)

    async def scenario():
        async with app.run_test() as pilot:
            open_log(app, pilot, events, scan, tmp_path)
            await until(lambda: app.state.last_failed == 1)
            await pilot.press("l")
            await until(lambda: isinstance(app.screen, LogScreen))
            await pilot.press("p")  # no pause from inside the modal
            await pilot.press("v")  # no view switch either
            assert not pause.is_set() and app.view_name == "plot"
            assert isinstance(app.screen, LogScreen)
            await pilot.press("q")  # q closes the log, it does not stop the scan
            await until(lambda: not isinstance(app.screen, LogScreen))
            assert not stop.is_set()
            events.put(None)
            await pilot.pause()

    run(scenario())


def test_q_again_while_stopping_asks_again_and_ctrl_c_quits_now(tmp_path):
    scan = scan_of()
    app, events, stop, _ = make_app(scan, tmp_path)
    feed_start(events, scan, tmp_path)

    async def scenario():
        async with app.run_test() as pilot:
            await pilot.press("q")
            assert stop.is_set() and app.note == "stopping…"
            await pilot.press("q")
            assert "still stopping" in app.note and "ctrl+c again" in app.note
            assert app.return_code is None
            await pilot.press("ctrl+c")  # the second press: quit now, scan or not
            await until(lambda: app.return_code is not None)

    run(scenario())


def test_ctrl_c_while_running_stops_the_scan_the_first_time(tmp_path):
    scan = scan_of()
    app, events, stop, _ = make_app(scan, tmp_path)
    feed_start(events, scan, tmp_path)

    async def scenario():
        async with app.run_test() as pilot:
            await pilot.press("ctrl+c")
            assert stop.is_set() and app.return_code is None
            events.put(None)
            await until(lambda: app.return_code is not None)

    run(scenario())


def test_a_burst_of_progress_and_worker_stats_does_not_rebuild_the_plot(tmp_path):
    scan = scan_of()
    app, events, _, _ = make_app(scan, tmp_path)
    feed_start(events, scan, tmp_path)
    feed_result(events, scan, 0, 1.0)
    points = scan.points()

    async def scenario():
        async with app.run_test() as pilot:
            await until(lambda: app.screen.plot_rebuilds >= 1)
            before = app.screen.plot_rebuilds
            for n in range(300):  # progress and throughput: the strip moves, the plot does not
                events.put(PointProgress(2, n, 300))
                events.put(WorkerStats(0, 10.0 + n))
            events.put(PointFinished(2, points[2].id, {"mean": 3.0}, 100, 1.0))  # a marker
            await until(lambda: "mean" in app.state.points[2].values)
            await until(lambda: app.screen.plot_rebuilds == before + 1)
            await pilot.pause(0.6)  # a few more ticks: no further rebuilds
            assert app.screen.plot_rebuilds == before + 1  # the one data change, drawn once
            events.put(None)
            await pilot.pause()

    run(scenario())


def test_a_finished_point_updates_its_table_cells_in_place(tmp_path):
    scan = scan_of()
    app, events, _, _ = make_app(scan, tmp_path, view="dashboard")
    feed_start(events, scan, tmp_path)
    feed_result(events, scan, 0, 1.0)

    async def scenario():
        async with app.run_test() as pilot:
            await until(
                lambda: app.screen.table.row_count == 3 and "value:mean" in app.screen.column_ids
            )
            rebuilt = app.screen.table_rebuilds
            feed_result(events, scan, 2, 3.0)
            await until(lambda: app.state.points[2].status == "done")
            await until(lambda: app.screen.table.get_cell("2", "value:mean") == "3")
            assert app.screen.table_rebuilds == rebuilt  # updated in place, order unchanged
            events.put(None)
            await pilot.pause()

    run(scenario())


def test_a_tick_before_the_dashboard_has_mounted_draws_nothing(tmp_path, monkeypatch):
    # the refresh timer can fire while the dashboard's children exist but its on_mount (which
    # adds the workers columns) has not run yet; such a tick must wait for the next one
    scan = scan_of()
    app, events, _, _ = make_app(scan, tmp_path, view="dashboard")
    feed_start(events, scan, tmp_path)
    events.put(PointStarted(0, scan.points()[0].id, 0, 1))  # a worker row to draw
    mount = DashboardScreen.on_mount

    def tick_first(screen):
        screen.app.tick()
        mount(screen)

    monkeypatch.setattr(DashboardScreen, "on_mount", tick_first)

    async def scenario():
        async with app.run_test() as pilot:
            await until(lambda: app.screen.query_one("#workers").row_count == 1)
            events.put(None)
            await pilot.pause()

    run(scenario())


def finish(events, scan, stopped=False):
    events.put(ScanFinished(n_done=3, n_failed=0, seconds=1.0, stopped=stopped))
    events.put(None)


def test_a_finished_scan_keeps_the_app_open_and_says_how_to_quit(tmp_path):
    scan = scan_of()
    app, events, stop, pause = make_app(scan, tmp_path)  # wait is on by default
    feed_start(events, scan, tmp_path)
    feed_result(events, scan, 0, 1.0)
    feed_result(events, scan, 1, 2.0)
    feed_result(events, scan, 2, 3.0)
    finish(events, scan)

    async def scenario():
        async with app.run_test(size=(120, 40)) as pilot:
            await until(lambda: "finished 3/3" in app.screen.status_text)
            await pilot.pause(0.6)  # several ticks after the end: the app stays open
            assert app.return_code is None
            assert "finished — press q to quit" in app.screen.status_text
            await pilot.press("v")  # every key works after the end, the views too
            await until(lambda: isinstance(app.screen, DashboardScreen))
            assert "finished — press q to quit" in app.screen._shown["overall"]
            await pilot.press("p")  # no pause after the end
            assert not pause.is_set()
            await pilot.press("q")  # q quits: the scan was not stopped by it
            await until(lambda: app.return_code is not None)
        assert not stop.is_set()

    run(scenario())


def test_ctrl_c_after_the_end_quits_without_stopping_anything(tmp_path):
    scan = scan_of()
    app, events, stop, _ = make_app(scan, tmp_path)
    feed_start(events, scan, tmp_path)
    finish(events, scan)

    async def scenario():
        async with app.run_test() as pilot:
            await until(lambda: "finished" in app.screen.status_text)
            await pilot.press("ctrl+c")
            await until(lambda: app.return_code is not None)
        assert not stop.is_set()

    run(scenario())


def test_no_wait_closes_the_app_as_soon_as_the_scan_has_finished(tmp_path):
    scan = scan_of()
    app, events, _, _ = make_app(scan, tmp_path, wait=False)
    feed_start(events, scan, tmp_path)
    finish(events, scan)

    async def scenario():
        async with app.run_test():
            await until(lambda: app.return_code is not None)

    run(scenario())


def test_a_scan_that_fails_closes_the_app_even_when_waiting(tmp_path):
    scan = scan_of()
    app, events, _, _ = make_app(scan, tmp_path)
    feed_start(events, scan, tmp_path)
    events.put(None)  # the scan thread ended without scan_finished (it raised)

    async def scenario():
        async with app.run_test():
            await until(lambda: app.return_code is not None)

    run(scenario())


def test_q_after_a_stopped_scan_still_exits_when_it_ends(tmp_path):
    scan = scan_of()
    app, events, stop, _ = make_app(scan, tmp_path)
    feed_start(events, scan, tmp_path)

    async def scenario():
        async with app.run_test() as pilot:
            await pilot.press("q")  # the user stops the scan: the app closes when it ends
            finish(events, scan, stopped=True)
            await until(lambda: app.return_code is not None)

    run(scenario())


def test_a_view_whose_widgets_are_not_all_there_waits_for_the_next_tick(tmp_path):
    """A tick can come while a view's widgets are not all on it (seen on a slow CI runner,
    where ``is_mounted`` was already true): the redraw waits for the next tick instead of
    failing on the missing widget, and text that could not be shown is not taken as shown."""
    from textual.css.query import NoMatches
    from textual.widgets import Footer

    scan = scan_of()
    app, events, _, _ = make_app(scan, tmp_path)
    feed_start(events, scan, tmp_path)

    async def scenario():
        async with app.run_test(size=(120, 40)) as pilot:
            await until(
                lambda: isinstance(app.screen, PlotScreen) and "done 0/3" in app.screen.status_text
            )
            screen = app.screen
            assert screen.ready
            await screen.query_one("#strip").remove()
            await screen.query_one(Footer).remove()
            assert not screen.ready
            screen.forget()
            app.tick()  # skips the redraw: no NoMatches
            assert screen.status_text == ""
            with pytest.raises(NoMatches):
                screen._show("strip", "text")
            assert screen.status_text == ""  # not recorded, so the next update tries again
            events.put(None)
            await pilot.pause()

    run(scenario())
