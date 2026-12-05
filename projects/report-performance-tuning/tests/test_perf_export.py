"""Reading Performance Analyzer exports: duration per visual, DAX time, the real query, and the timing comparison."""

import json

import pytest

from conftest import EXPORTS
from perf_check import compare_runs
from perf_check.performance_export import (
    durations_by_visual, load_export, parse_time, real_queries, save_real_queries, visual_runs)

MATRIX = "Inventory by material group"


def exports(*names):
    return [load_export(EXPORTS / name) for name in names]


def test_the_export_has_the_real_structure():
    export = load_export(EXPORTS / "before_run1.json")
    assert export["version"] == "1.1.0"
    names = {event["name"] for event in export["events"]}
    assert {"User Action", "Visual Container Lifecycle", "Query", "Execute Semantic Query", "Execute DAX Query",
            "Execute Query", "Serialize Rowset", "Render", "Visual Update"} <= names


def test_a_file_that_is_not_an_export_is_refused(tmp_path):
    path = tmp_path / "other.json"
    path.write_text(json.dumps({"rows": []}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_export(path)


def test_duration_per_visual():
    runs = {run["title"] or run["visual_id"]: run for run in visual_runs(exports("before_run1.json")[0])}
    matrix = runs[MATRIX]
    assert matrix["visual_type"] == "pivotTable"
    assert matrix["total_ms"] == 21400
    assert matrix["dax_ms"] == 20760
    assert matrix["other_ms"] == 640
    assert matrix["row_count"] == 9
    # A text box sends no query: all of its time is drawing
    textbox = [run for run in runs.values() if run["visual_type"] == "textbox"][0]
    assert textbox["dax_ms"] == 0 and textbox["query_text"] == ""


def test_the_real_query_is_the_one_power_bi_sent(tmp_path):
    before_query = real_queries(exports("before_run1.json")[0])[MATRIX]
    after_query = real_queries(exports("after_run1.json")[0])[MATRIX]
    # The query evaluates the filter measures for every material group x material x plant before it filters
    assert "'dim_material'[material]" in before_query and "'dim_plant'[plant]" in before_query
    assert "[Value Change In Selected Bands (before)]" in before_query
    assert "[Value Change In Selected Bands]" in after_query and "(before)" not in after_query
    paths = save_real_queries(exports("after_run1.json")[0], tmp_path)
    assert sorted(path.name for path in paths) == [
        "Inventory_by_material_group.dax", "Moving_price_change_band.dax",
        "Stock_value_EUR.dax", "Stock_value_change_band.dax"]


def test_runs_are_collected_per_visual():
    collected = durations_by_visual(exports("before_run1.json", "before_run2.json"))
    assert collected[MATRIX]["total_ms"] == [21400, 22980]
    assert collected["Stock value (EUR)"]["total_ms"] == [1910, 2040]


def test_seconds_range_and_cautious_speed_up():
    assert compare_runs.seconds_range([21400, 22980]) == "21.4-23.0 s"
    assert compare_runs.seconds_range([900, 940]) == "0.9 s"
    # fastest before / slowest after: never flatter than the runs allow
    assert compare_runs.at_least_times_faster([21400, 22980], [8150, 8820]) == 2.4


def test_compare_visuals_lists_the_slowest_first():
    rows = compare_runs.compare_visuals(exports("before_run1.json", "before_run2.json"),
                                        exports("after_run1.json", "after_run2.json"))
    assert rows[0]["visual"] == MATRIX
    assert rows[0]["before"] == "21.4-23.0 s"
    assert rows[0]["after"] == "8.2-8.8 s"
    assert rows[0]["times_faster"] == 2.4


def test_same_moment_check():
    before = exports("before_run1.json", "before_run2.json")
    assert compare_runs.same_moment(before, exports("after_run1.json", "after_run2.json"))
    assert not compare_runs.same_moment(before, exports("after_next_day.json"))


def test_parse_time_keeps_milliseconds():
    assert parse_time("2026-03-02T09:15:04.250Z").microsecond == 250000
