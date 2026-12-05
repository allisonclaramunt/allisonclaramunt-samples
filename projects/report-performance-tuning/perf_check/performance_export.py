"""Read a Power BI Desktop Performance Analyzer export (the JSON file behind "Export").

The export is a flat list of events. Every event has a name, a start and an id; most have an end and a parentId.
Each visual on the page is one "Visual Container Lifecycle" event; its children say where the time went:

    Visual Container Lifecycle          (one visual, from start to drawn)
    ├── Query                           (the visual asks for its data)
    │   └── Execute Semantic Query
    │       └── Execute DAX Query       metrics.QueryText = the DAX query Power BI really sent, metrics.RowCount
    └── Render                          (drawing)

Example:
    export = load_export("data/performance_analyzer/before_run1.json")
    for run in visual_runs(export):
        print(run["title"], run["total_ms"], run["dax_ms"])
"""

import json
from datetime import datetime
from pathlib import Path

LIFECYCLE = "Visual Container Lifecycle"
DAX_QUERY = "Execute DAX Query"


def load_export(path):
    """The export file as a dict. Desktop writes UTF-8 with a byte-order mark, so read it with utf-8-sig."""
    with open(Path(path), encoding="utf-8-sig") as handle:
        export = json.load(handle)
    check_export_shape(export, path)
    return export


def check_export_shape(export, path="export"):
    """Stop early on a file that is not a Performance Analyzer export.

    Example: check_export_shape({"version": "1.1.0", "events": []}) -> None
    """
    if not isinstance(export, dict) or "events" not in export or "version" not in export:
        raise ValueError("%s is not a Performance Analyzer export (needs 'version' and 'events')" % path)
    for event in export["events"]:
        if "name" not in event or "id" not in event or "start" not in event:
            raise ValueError("%s has an event without name, id or start: %r" % (path, event))


def parse_time(text):
    """An event time as a datetime (UTC, naive).

    Example: parse_time("2026-03-02T09:15:04.250Z") -> datetime(2026, 3, 2, 9, 15, 4, 250000)
    """
    return datetime.strptime(text.rstrip("Z"), "%Y-%m-%dT%H:%M:%S.%f")


def duration_ms(event):
    """Milliseconds between start and end of one event; None when the event has no end (a user action)."""
    if "end" not in event:
        return None
    delta = parse_time(event["end"]) - parse_time(event["start"])
    return round(delta.total_seconds() * 1000)


def lifecycle_of(event, events_by_id):
    """The Visual Container Lifecycle event an event belongs to, found by walking up its parents."""
    current = event
    while current is not None:
        if current["name"] == LIFECYCLE:
            return current
        current = events_by_id.get(current.get("parentId"))
    return None


def visual_runs(export):
    """One dict per visual and refresh: title, type, id, start, total_ms, dax_ms, other_ms, query_text, row_count.

    total_ms = the whole lifecycle; dax_ms = the DAX queries inside it; other_ms = the rest (visual display, waiting).
    """
    events = export["events"]
    events_by_id = {event["id"]: event for event in events}
    runs = {}
    # Step 1: one entry per lifecycle
    for event in events:
        if event["name"] == LIFECYCLE:
            metrics = event.get("metrics", {})
            runs[event["id"]] = {
                "visual_id": metrics.get("visualId", ""),
                "title": metrics.get("visualTitle", ""),
                "visual_type": metrics.get("visualType", ""),
                "start": parse_time(event["start"]),
                "total_ms": duration_ms(event) or 0,
                "dax_ms": 0,
                "query_text": "",
                "row_count": None,
            }
    # Step 2: add the DAX queries to the lifecycle they belong to
    for event in events:
        if event["name"] != DAX_QUERY:
            continue
        owner = lifecycle_of(event, events_by_id)
        if owner is None:
            continue
        run = runs[owner["id"]]
        run["dax_ms"] += duration_ms(event) or 0
        metrics = event.get("metrics", {})
        if not run["query_text"]:
            run["query_text"] = metrics.get("QueryText", "")
            run["row_count"] = metrics.get("RowCount")
    # Step 3: what is not DAX
    result = []
    for run in runs.values():
        run["other_ms"] = run["total_ms"] - run["dax_ms"]
        result.append(run)
    return sorted(result, key=lambda run: run["start"])


def visual_key(run):
    """How a visual is matched between two exports: its title, or its id when it has no title."""
    return run["title"] or run["visual_id"]


def durations_by_visual(exports):
    """Collect every run of every visual over several exports.

    Returns {visual key: {"title", "visual_type", "total_ms": [..], "dax_ms": [..]}}.
    """
    collected = {}
    for export in exports:
        for run in visual_runs(export):
            entry = collected.setdefault(visual_key(run), {
                "title": visual_key(run), "visual_type": run["visual_type"], "total_ms": [], "dax_ms": []})
            entry["total_ms"].append(run["total_ms"])
            entry["dax_ms"].append(run["dax_ms"])
    return collected


def export_moment(export):
    """The time the export starts: its earliest event."""
    return min(parse_time(event["start"]) for event in export["events"])


def real_queries(export):
    """{visual key: the DAX query Power BI really sent}, for visuals that queried the model."""
    queries = {}
    for run in visual_runs(export):
        if run["query_text"]:
            queries.setdefault(visual_key(run), run["query_text"])
    return queries


def save_real_queries(export, folder):
    """Write each visual's real query to <folder>/<visual>.dax, to run it again as it is. Returns the paths."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, query in real_queries(export).items():
        safe = "_".join("".join(ch if ch.isalnum() else " " for ch in name).split()) or "visual"
        path = folder / (safe + ".dax")
        path.write_text(query, encoding="utf-8")
        paths.append(path)
    return paths
