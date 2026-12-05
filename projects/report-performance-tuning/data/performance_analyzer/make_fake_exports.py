"""Write the fake Performance Analyzer exports of this project (fictitious timings, the real export structure).

    python projects/report-performance-tuning/data/performance_analyzer/make_fake_exports.py

The structure follows what Power BI Desktop writes on "Export" in the Performance Analyzer pane (version 1.1.0):
{"version", "events": [...], "sessionId"}. One "User Action" per refresh, then per visual a "Visual Container Lifecycle"
with its children Query > Execute Semantic Query > Execute DAX Query (metrics.QueryText, metrics.RowCount) > Execute Query >
Serialize Rowset, and Render > Data View Transform / Visual Update. Times are UTC with milliseconds.

Files:
    before_run1.json, before_run2.json   the page with the slow measures, two refreshes, 09:15 and 09:21
    after_run1.json,  after_run2.json    the same page with the fast measures, 09:28 and 09:34 (same session)
    after_next_day.json                  the fast page measured a day later: the tool must warn
"""

import json
from datetime import datetime, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent
SESSION = "00000000-0000-0000-0000-000000000000"

MATRIX_QUERY = """DEFINE
	VAR __DS0FilterTable =
		TREATAS({"Increase 2,500 EUR or more", "Decrease 2,500 EUR or more"}, 'value_change_band'[band_name])

	VAR __DS0FilterTable2 =
		TREATAS({"Up 20 % or more", "Down 20 % or more"}, 'price_change_band'[band_name])

	VAR __ValueFilterDM0 =
		FILTER(
			KEEPFILTERS(
				SUMMARIZECOLUMNS(
					'dim_material'[material_group],
					'dim_material'[material],
					'dim_plant'[plant],
					__DS0FilterTable,
					__DS0FilterTable2,
					"Value_Change_In_Selected_Bands", 'fact_inventory_position'[Value Change In Selected Bands{suffix}],
					"Price_Change_In_Selected_Bands", 'fact_inventory_position'[Price Change In Selected Bands{suffix}]
				)
			),
			[Value_Change_In_Selected_Bands] = 1 && [Price_Change_In_Selected_Bands] = 1
		)

	VAR __DS0Core =
		SUMMARIZECOLUMNS(
			ROLLUPADDISSUBTOTAL('dim_material'[material_group], "IsGrandTotalRowTotal"),
			__DS0FilterTable,
			__DS0FilterTable2,
			__ValueFilterDM0,
			"Stock_Value_EUR", 'fact_inventory_position'[Stock Value EUR],
			"Stock_Value_Change_EUR", 'fact_inventory_position'[Stock Value Change EUR],
			"Moving_Price_Local", 'fact_inventory_position'[Moving Price Local{suffix}],
			"Moving_Price_Change__", 'fact_inventory_position'[Moving Price Change %{suffix}]
		)

	VAR __DS0PrimaryWindowed =
		TOPN(502, __DS0Core, [IsGrandTotalRowTotal], 0, 'dim_material'[material_group], 1)

EVALUATE
	__DS0PrimaryWindowed

ORDER BY
	[IsGrandTotalRowTotal] DESC, 'dim_material'[material_group]
"""

SLICER_QUERY = """DEFINE
	VAR __DS0Core =
		VALUES('{table}'[band_name])

	VAR __DS0PrimaryWindowed =
		TOPN(101, __DS0Core, '{table}'[band_name], 1)

EVALUATE
	__DS0PrimaryWindowed

ORDER BY
	'{table}'[band_name]
"""

CARD_QUERY = """EVALUATE
	ROW("Stock_Value_EUR", 'fact_inventory_position'[Stock Value EUR])
"""


class EventWriter:
    """Builds the event list of one export, with ids that are unique inside the file."""

    def __init__(self, id_base):
        self.events = []
        self.counter = 0
        self.id_base = id_base

    def next_id(self):
        self.counter += 1
        return "00000000-0000-0000-0000-%07d%05d" % (self.id_base, self.counter)

    def add(self, name, start, end=None, parent=None, component=None, metrics=None, event_id=None):
        event = {"name": name}
        if component:
            event["component"] = component
        event["start"] = stamp(start)
        if end is not None:
            event["end"] = stamp(end)
        event["id"] = event_id or self.next_id()
        if parent:
            event["parentId"] = parent
        if metrics is not None:
            event["metrics"] = metrics
        self.events.append(event)
        return event["id"]


def stamp(moment):
    """A datetime as the export writes it: 2026-03-02T09:15:04.250Z."""
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (moment.microsecond // 1000)


def ms(count):
    return timedelta(milliseconds=count)


def add_visual(writer, start, visual, run_number):
    """One visual's lifecycle with its query and render children. visual = dict from page_visuals()."""
    total, dax = visual["total_ms"], visual["dax_ms"]
    end = start + ms(total)
    lifecycle_id = "%s-%020d" % (visual["visual_id"], run_number * 100 + len(writer.events))
    writer.add("Visual Container Lifecycle", start, end, event_id=lifecycle_id, metrics={
        "status": 1, "visualTitle": visual["title"], "visualId": visual["visual_id"],
        "visualType": visual["visual_type"], "initialLoad": False})
    render_start = start + ms(total - visual["render_ms"])
    if visual["query"]:
        query_end = render_start
        query_id = writer.add("Query", start + ms(2), query_end, parent=lifecycle_id)
        writer.add("Query Generation", start + ms(2), start + ms(6), parent=query_id)
        writer.add("Query Pending", start + ms(6), start + ms(9), parent=query_id)
        semantic_id = writer.add("Execute Semantic Query", start + ms(9), start + ms(12 + dax), parent=query_id,
                                 component="DSE")
        writer.add("Open Connection", start + ms(9), start + ms(11), parent=semantic_id, component="DSE")
        dax_id = writer.add("Execute DAX Query", start + ms(11), start + ms(11 + dax), parent=semantic_id,
                            component="DSE", metrics={"QueryText": visual["query"], "RowCount": visual["rows"]})
        execute_id = writer.add("Execute Query", start + ms(12), start + ms(10 + dax), parent=dax_id, component="AS")
        writer.add("Serialize Rowset", start + ms(8 + dax), start + ms(10 + dax), parent=execute_id, component="AS")
        writer.add("Parse Query Result", start + ms(12 + dax), start + ms(14 + dax), parent=query_id)
    render_id = writer.add("Render", render_start, end, parent=lifecycle_id)
    writer.add("Data View Transform", render_start + ms(1), render_start + ms(2), parent=render_id)
    writer.add("Visual Update", render_start + ms(2), end, parent=render_id)


def page_visuals(slow, run_number):
    """The five visuals of the inventory page with fictitious timings for one refresh."""
    suffix = " (before)" if slow else ""
    matrix_total = [21400, 22980][run_number - 1] if slow else [8160, 8820][run_number - 1]
    card_total = [1910, 2040][run_number - 1] if slow else [1180, 1260][run_number - 1]
    return [
        {"visual_id": "a1f0c2d3e4b5a6970001", "title": "", "visual_type": "textbox",
         "total_ms": 95, "dax_ms": 0, "render_ms": 90, "query": "", "rows": 0},
        {"visual_id": "a1f0c2d3e4b5a6970002", "title": "Stock value change band", "visual_type": "slicer",
         "total_ms": 310 + run_number * 12, "dax_ms": 240, "render_ms": 40,
         "query": SLICER_QUERY.replace("{table}", "value_change_band"), "rows": 6},
        {"visual_id": "a1f0c2d3e4b5a6970003", "title": "Moving price change band", "visual_type": "slicer",
         "total_ms": 298 + run_number * 9, "dax_ms": 231, "render_ms": 38,
         "query": SLICER_QUERY.replace("{table}", "price_change_band"), "rows": 7},
        {"visual_id": "a1f0c2d3e4b5a6970004", "title": "Stock value (EUR)", "visual_type": "card",
         "total_ms": card_total, "dax_ms": card_total - 120, "render_ms": 70, "query": CARD_QUERY, "rows": 1},
        {"visual_id": "a1f0c2d3e4b5a6970005", "title": "Inventory by material group", "visual_type": "pivotTable",
         "total_ms": matrix_total, "dax_ms": matrix_total - 640, "render_ms": 410,
         "query": MATRIX_QUERY.replace("{suffix}", suffix), "rows": 9},
    ]


def make_export(start, slow, run_number, id_base):
    """One export: a monitoring start, a refresh, and the lifecycle of every visual on the page."""
    writer = EventWriter(id_base)
    writer.add("User Action", start, component="Report Canvas", metrics={"sourceLabel": "UserAction_StartedMonitoring"})
    refresh_at = start + ms(2690)
    writer.add("User Action", refresh_at, component="Report Canvas", metrics={"sourceLabel": "UserAction_Refresh"})
    for offset, visual in enumerate(page_visuals(slow, run_number)):
        add_visual(writer, refresh_at + ms(20 + offset * 3), visual, run_number)
    return {"version": "1.1.0", "events": writer.events, "sessionId": SESSION}


def write_export(name, export):
    # Desktop writes UTF-8 with a byte-order mark; do the same so the reader is tested on it
    (OUT / name).write_bytes(json.dumps(export, indent=2).encode("utf-8-sig"))


def main():
    day = datetime(2026, 3, 2, 9, 15, 4, 250000)
    write_export("before_run1.json", make_export(day, True, 1, 1))
    write_export("before_run2.json", make_export(day + timedelta(minutes=6), True, 2, 2))
    write_export("after_run1.json", make_export(day + timedelta(minutes=13), False, 1, 3))
    write_export("after_run2.json", make_export(day + timedelta(minutes=19), False, 2, 4))
    write_export("after_next_day.json", make_export(day + timedelta(days=1), False, 1, 5))
    print("wrote 5 exports to", OUT)


if __name__ == "__main__":
    main()
