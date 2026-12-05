"""Draw the diagrams of the conformed-dimensions-scd2 project as SVG files.

    python projects/conformed-dimensions-scd2/diagrams/source/diagrams.py
    python tools/diagrams/render_png.py projects/conformed-dimensions-scd2/diagrams/*.svg

Writes 01_framework.svg, 02_build_steps.svg, 03_scd2_and_members.svg, 04_data_model.svg, 05_folder_map.svg,
06_tests.svg, 07_harmonise.svg and 08_text_language.svg next to this folder.
Colours, rules and the checklist: tools/diagrams/README.md.
"""
import sys
from html import escape
from pathlib import Path

# projects/<name>/diagrams/source/diagrams.py -> parents[4] is the repository root
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "diagrams"))

from svgkit import FONT, STYLE, Svg  # noqa: E402

OUT = Path(__file__).resolve().parents[1]
W = 1240
BOX_TEXT = 12.5


# ------------------------------------------------------------------ small helpers
def warn_if_too_wide(lines, width, size=BOX_TEXT):
    """Print a warning when a line will not fit its box (rough width per character)."""
    for i, line in enumerate(lines):
        per_char = size * (0.6 if i == 0 else 0.55)
        if len(line) * per_char > width - 16:
            print(f"  WARNING: '{line}' may not fit a {width} px box")


def box(s, x, y, w, lines, kind, h=None):
    """A box whose height follows its number of lines. Returns (x, y, w, h)."""
    warn_if_too_wide(lines, w)
    h = h or len(lines) * (BOX_TEXT + 5) + 16
    return s.box(x, y, w, h, lines, kind=kind, size=BOX_TEXT)


def db(s, x, y, w, lines, kind, h=None):
    warn_if_too_wide(lines, w)
    h = h or len(lines) * (BOX_TEXT + 5) + 28
    return s.db(x, y, w, h, lines, kind=kind, size=BOX_TEXT)


def badge(s, x, y, label):
    """A dark circle with the step number, on the top-left corner of a box."""
    s.parts.append(f'<circle cx="{x}" cy="{y}" r="12" fill="#37474f"/>')
    s.parts.append(f'<text x="{x}" y="{y + 4.5}" text-anchor="middle" font-family="{FONT}" font-size="12.5" '
                   f'font-weight="700" fill="#ffffff">{label}</text>')


def mid_y(rect):
    return rect[1] + rect[3] / 2


def bottom(rect):
    return rect[1] + rect[3]


def footer(s, y, lines):
    s.text(30, y, lines, size=12, anchor="start", color="#37474f")


# ------------------------------------------------------------------ 01 framework
def draw_framework():
    s = Svg(W, 700, "Conformed Gold dimensions: two SAP source systems, one template, one shared library")

    # Silver: change rows from both systems
    s.container(30, 60, 260, 340, "lh_silver (Silver)")
    db(s, 45, 95, 230, ["sys_a_kna1, sys_a_t005", "SYS_A change rows,", "one valid_from per change"], "existing")
    db(s, 45, 195, 230, ["sys_b_kna1, sys_b_t005", "SYS_B change rows,", "one valid_from per change"], "existing")
    db(s, 45, 295, 230, ["sys_a_t005t, sys_b_t005t", "country names in", "several languages"], "existing")

    # The template and the library
    template = box(s, 360, 65, 190, ["nb_template_dimension", "copied once per", "dimension: FILL IN", "blocks and a guard"],
                   "new")
    library = box(s, 570, 65, 190, ["nb_lib_dimensions", "shared functions: keys,", "SCD2, harmonise, texts,",
                                    "-1 / -2, checks"], "new")

    # The dimension notebooks
    s.container(360, 190, 400, 280, "Dimension notebooks (copies of the template)")
    country_nb = box(s, 380, 230, 360, ["nb_dim_country", "T005 countries with T005T names:",
                                        "E > D > local, text history on", "structural checks stop the load"], "new")
    customer_nb = box(s, 380, 365, 360, ["nb_dim_customer", "KNA1 customers, no text block;",
                                         "country as CountryKey + LAND1", "structural checks stop the load"], "new")
    badge(s, 380, 230, "1")
    badge(s, 380, 365, "2")
    s.arrow([(455, bottom(template)), (455, 188)], label="copy", label_at=(462, 179), label_anchor="start")
    s.arrow([(665, bottom(library)), (665, 188)], label="%run", label_at=(672, 179), label_anchor="start",
            dashed=True)

    # Gold
    s.container(880, 190, 330, 280, "lh_gold (Gold)")
    country_dim = db(s, 900, 230, 290, ["dim_country", "one row per version,", "plus the -1 and -2 rows"], "ok", h=92)
    customer_dim = db(s, 900, 365, 290, ["dim_customer", "CountryKey + LAND1; the", "name stays in dim_country"], "ok",
                      h=92)
    s.arrow([(290, 300), (358, 300)], label="read")
    s.arrow([(740, 262), (898, 262)], label="writes")
    s.arrow([(740, 427), (898, 427)], label="writes")
    s.arrow([(900, 305), (820, 305), (820, 385), (742, 385)], dashed=True,
            label="link", label_at=(826, 352), label_anchor="start")

    # Metadata database and the checks after the load
    s.container(30, 500, 730, 135, "sqldb_meta (schema meta)")
    column_map = db(s, 50, 530, 280, ["meta.column_map", "is_key = 'X' marks the SAP", "primary-key fields"], "new")
    dq_check = db(s, 460, 530, 280, ["meta.dq_check", "the same 3 stop rules per", "dimension, for after the load"], "new")
    engine = box(s, 880, 525, 330, ["DQ engine of the platform", "runs the meta.dq_check rules", "after the load; not part of",
                                    "this project"], "existing")
    badge(s, 880, 525, "3")
    s.arrow([(330, mid_y(column_map)), (400, mid_y(column_map)), (400, 472)], label="key flags",
            label_at=(406, 494), label_anchor="start")
    s.arrow([(740, mid_y(dq_check)), (878, mid_y(dq_check))], label="rules")
    s.arrow([(1045, bottom(customer_dim)), (1045, 523)], label="reads", label_at=(1052, 498), label_anchor="start")

    footer(s, 668, ["Numbers = execution order: the country dimension is built first, the customer dimension links to it,"
                    " and the registered checks run after the load.",
                    "Dashed frames group the items by where they live. The dashed arrows are a library load and a lookup."])
    s.save(OUT / "01_framework.svg", auto_legend=True)


# ------------------------------------------------------------------ 02 build steps
def draw_build_steps():
    s = Svg(W, 1122, "What one dimension notebook runs, step by step")
    s.container(320, 60, 580, 1025, "nb_dim_<dimension>: a copy of nb_template_dimension")

    x, w, gap = 360, 520, 28
    steps = [
        ["stop_if_placeholders_left", "stops a copy that still holds", "a <placeholder> parameter"],
        ["business_key_for", "reads is_key = 'X' from meta.column_map and",
         "drops MANDT and SPRAS: KUNNR is the code left"],
        ["prepare_system_versions (SYS_A, then SYS_B)", "SCD Type 2 versions per system: drops rows",
         "delivered twice, ends each version the day before", "the next, merges rows that repeat the one before"],
        ["combine_systems", "SYS_A wins; SYS_B fills NULL or blank fields",
         "with the SYS_B value valid at that time"],
        ["add_text (optional block)", "filled text first, then E > D > local, SYS_A",
         "before SYS_B; text history cuts new versions"],
        ["add_links", "another dimension as its key + code: empty code",
         "-2 on an optional link, code not found -1"],
        ["finish_dimension", "KUNNR -> CustomerCode, member_key, version_key,",
         "then the -1 Not available and -2 Not assigned rows"],
        ["run_checks", "one current version, no gaps or overlaps, unique",
         "version_key; a link not found only warns"],
    ]
    rects, top = [], 100
    for n, lines in enumerate(steps, start=1):
        rect = box(s, x, top, w, lines, "new")
        badge(s, x, top, str(n))
        if rects:
            prev = rects[-1]
            label = "none left" if n == 2 else None
            s.arrow([(620, bottom(prev)), (620, top - 2)], label=label,
                    label_at=(628, bottom(prev) + gap / 2 + 4) if label else None, label_anchor="start")
        rects.append(rect)
        top = bottom(rect) + gap

    # Decision after the checks, then the write
    dec_cy = top + 48
    s.arrow([(620, bottom(rects[-1])), (620, dec_cy - 48 - 2)])
    s.decision(620, dec_cy, 230, 96, ["Did a stop", "check fail?"])
    write_top = dec_cy + 48 + gap
    write = box(s, x, write_top, w, ["write_gold_table", "replaces lh_gold.dim_<dimension>"], "new")
    badge(s, x, write_top, "9")
    s.arrow([(620, dec_cy + 48), (620, write_top - 2)], label="no", label_at=(628, dec_cy + 48 + gap / 2 + 4),
            label_anchor="start")

    # Inputs on the left, each next to the step that reads it
    def input_db(step_rect, lines, kind):
        rect = db(s, 40, mid_y(step_rect) - 40, 240, lines, kind, h=80)
        s.arrow([(280, mid_y(step_rect)), (358, mid_y(step_rect))])
        return rect

    input_db(rects[1], ["meta.column_map", "the key flag of each", "SAP table field"], "new")
    input_db(rects[2], ["lh_silver.sys_a_<table>", "and sys_b_<table>:", "change rows of both systems"], "existing")
    input_db(rects[4], ["sys_a_t005t, sys_b_t005t", "country texts", "(nb_dim_country only)"], "existing")
    input_db(rects[5], ["lh_gold.dim_country", "its member keys", "(nb_dim_customer only)"], "ok")

    # Outcomes on the right
    stopped = box(s, 1020, mid_y(rects[0]) - 34, 200, ["Copy stopped", "names the parameters that",
                                                      "still hold a placeholder"], "error", h=68)
    s.arrow([(880, mid_y(rects[0])), (1018, mid_y(rects[0]))], label="placeholder left", label_at=(960, mid_y(rects[0])))
    box(s, 1020, dec_cy - 34, 200, ["Load stopped", "nothing is written;", "Gold keeps the last load"], "error", h=68)
    s.arrow([(735, dec_cy), (1018, dec_cy)], label="yes", label_at=(800, dec_cy))
    gold = db(s, 1020, mid_y(write) - 40, 200, ["lh_gold.dim_<dimension>", "every version plus", "the -1 / -2 rows"], "ok",
              h=80)
    s.arrow([(880, mid_y(write)), (1018, mid_y(write))], label="replaces", label_at=(960, mid_y(write)))

    footer(s, 1108, ["Numbers = execution order. The dashed frame holds the steps one dimension notebook runs. "
                     "After the load, the same three stop rules run again from meta.dq_check."])
    s.save(OUT / "02_build_steps.svg", auto_legend=True)


# ------------------------------------------------------------------ 03 SCD2 versions and reserved members
def draw_scd2_and_members():
    s = Svg(W, 1000, "SCD Type 2 versions of one customer, and the two reserved members")
    s.text(30, 68, ["lh_gold.dim_customer, customer 0000100023: four versions, then the -1 and -2 rows "
                    "every dimension carries"], size=13, anchor="start", bold_first=True)
    rows = [
        ["member_key", "version_key", "CustomerCode", "NAME1", "ORT01", "STCEG", "CountryKey", "valid_from",
         "valid_to", "is_current", "What happened"],
        ["M23", "V1", "0000100023", "Contoso Retail", "Vienna", "(blank)", "M-AT", "2021-01-01", "2021-05-31", "false",
         ["First SYS_A row;", "the VAT number is blank"]],
        ["M23", "V2", "0000100023", "Contoso Retail", "Vienna", "ATU00000001", "M-AT", "2021-06-01", "2023-04-30",
         "false", ["SYS_B has the VAT number", "from 2021-06-01 and fills it"]],
        ["M23", "V3", "0000100023", "Contoso Retail", "Graz", "ATU00000001", "M-AT", "2023-05-01", "2024-08-31",
         "false", ["Moved to Graz"]],
        ["M23", "V4", "0000100023", "Contoso Retail", "Vienna", "ATU00000001", "M-AT", "2024-09-01", "9999-12-31",
         "true", ["Back to Vienna: still a new", "version, with its own key"]],
        ["-1", "-1", "-1", "Not available", "", "", "-1", "1900-01-01", "9999-12-31", "true",
         ["Reserved: a value should", "exist but was not found"]],
        ["-2", "-2", "-2", "Not assigned", "", "", "-2", "1900-01-01", "9999-12-31", "true",
         ["Reserved: the source", "says there is none"]],
    ]
    widths = [88, 88, 104, 112, 66, 104, 88, 90, 90, 76, 274]
    table_h = s.table(30, 84, widths, rows, size=12)
    note_y = 84 + table_h + 22
    s.text(30, note_y, ["member_key stays the same on every version; version_key is new on every version. Both are "
                        "hashed numbers, shown here as M23, V1 to V4 and M-AT (Austria).",
                        "Each version ends the day before the next one starts; the last one ends on 9999-12-31 and is "
                        "the current one. The SYS_B name Contoso Retail GmbH never replaces the SYS_A name."],
           size=12, anchor="start", color="#37474f")

    # Decision tree: how a link code becomes a key
    t = note_y + 62
    s.text(30, t, ["How a customer version gets its CountryKey (link_dimension, from LAND1)"], size=13, anchor="start",
           bold_first=True)
    start = box(s, 40, t + 165, 210, ["link_dimension", "looks up LAND1 in", "lh_gold.dim_country"], "new")
    a_cx, a_cy = 400, mid_y(start)
    s.decision(a_cx, a_cy, 250, 130, ["Is LAND1 empty, or a", "code the source", "confirms as none?"])
    s.arrow([(250, a_cy), (a_cx - 125 - 2, a_cy)])

    b_cx, b_cy = 700, t + 105
    c_cx, c_cy = 700, t + 315
    s.decision(b_cx, b_cy, 210, 100, ["Is the link", "mandatory?"])
    s.decision(c_cx, c_cy, 210, 100, ["Is LAND1 found", "in dim_country?"])
    s.arrow([(a_cx, a_cy - 65), (a_cx, b_cy), (b_cx - 105 - 2, b_cy)], label="yes",
            label_at=(a_cx + 8, a_cy - 70), label_anchor="start")
    s.arrow([(a_cx, a_cy + 65), (a_cx, c_cy), (c_cx - 105 - 2, c_cy)], label="no",
            label_at=(a_cx + 8, a_cy + 90), label_anchor="start")

    ox, ow = 930, 280
    b_yes = box(s, ox, b_cy - 95, ow, ["-1 Not available", "a mandatory link may not be", "empty: the value should exist"],
                "ok", h=68)
    b_no = box(s, ox, b_cy + 25, ow, ["-2 Not assigned", "0000100025, a one-time customer", "with no country"], "ok", h=68)
    c_yes = box(s, ox, c_cy - 95, ow, ["The country's member key", "0000100023 with AT", "-> Austria's key, M-AT"], "ok",
                h=68)
    c_no = box(s, ox, c_cy + 25, ow, ["-1 Not available", "0000100026 with XX; the", "check_link_found warning counts it"],
               "ok", h=68)
    s.arrow([(b_cx, b_cy - 50), (b_cx, mid_y(b_yes)), (ox - 2, mid_y(b_yes))], label="yes",
            label_at=(b_cx + 8, b_cy - 60), label_anchor="start")
    s.arrow([(b_cx + 105, b_cy), (b_cx + 140, b_cy), (b_cx + 140, mid_y(b_no)), (ox - 2, mid_y(b_no))], label="no",
            label_at=(b_cx + 112, b_cy - 2), label_anchor="start")
    s.arrow([(c_cx, c_cy - 50), (c_cx, mid_y(c_yes)), (ox - 2, mid_y(c_yes))], label="yes",
            label_at=(c_cx + 8, c_cy - 60), label_anchor="start")
    s.arrow([(c_cx + 105, c_cy), (c_cx + 140, c_cy), (c_cx + 140, mid_y(c_no)), (ox - 2, mid_y(c_no))], label="no",
            label_at=(c_cx + 112, c_cy - 2), label_anchor="start")

    box(s, 40, t + 300, 250, ["The rule", "-2 needs evidence from the", "source. Any doubt means -1."], "plain")
    s.h = bottom(c_no) + 20
    s.save(OUT / "03_scd2_and_members.svg", auto_legend=True)


# ------------------------------------------------------------------ helpers for tables, trees and cards
ROW_H = 17


def raw_text(s, x, y, text, size=12, weight="400", color="#263238", anchor="start"):
    """One line of text with a free font weight."""
    s.parts.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="{FONT}" font-size="{size}" '
                   f'font-weight="{weight}" fill="{color}">{escape(text)}</text>')


def warn_if_longer(text, width, per_char):
    if len(text) * per_char > width:
        print(f"  WARNING: '{text}' may not fit {width} px")


def entity(s, x, y, w, name, purpose, columns, kind, name_w=118, key_w=34):
    """A table card: the table name (bold), what it is for, then one line per column: name, key marker, meaning.

    columns = list of (column, key, meaning); a meaning may be a list of lines.
    Returns the rectangle and the middle y of each column's line, to start or end an arrow there.
    """
    fill, stroke, color = STYLE[kind]
    s._use(kind)
    head_h = 30 + 16 * len(purpose) + 4
    n_lines = sum(len(m) if isinstance(m, list) else 1 for _, _, m in columns)
    h = head_h + n_lines * ROW_H + 8
    s.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{stroke}" '
                   f'stroke-width="1.6"/>')
    raw_text(s, x + 12, y + 21, name, size=13, weight="700", color=color)
    warn_if_longer(name, w - 24, 7.6)
    for i, line in enumerate(purpose):
        raw_text(s, x + 12, y + 38 + i * 16, line, size=12, color=color)
        warn_if_longer(line, w - 24, 6.3)
    s.parts.append(f'<line x1="{x + 8}" y1="{y + head_h - 2}" x2="{x + w - 8}" y2="{y + head_h - 2}" '
                   f'stroke="{stroke}" stroke-width="0.8" opacity="0.6"/>')
    row_y, cy = {}, y + head_h + 12
    meaning_x = x + 12 + name_w + key_w
    for column, key, meaning in columns:
        lines = meaning if isinstance(meaning, list) else [meaning]
        raw_text(s, x + 12, cy, column, size=12, weight="600")
        warn_if_longer(column, name_w - 6, 7.0)
        if key:
            raw_text(s, x + 12 + name_w, cy, key, size=10.5, weight="700", color=stroke)
        for j, line in enumerate(lines):
            raw_text(s, meaning_x, cy + j * ROW_H, line, size=12, color="#37474f")
            warn_if_longer(line, x + w - meaning_x - 8, 6.3)
        row_y[column] = cy - 4
        cy += ROW_H * len(lines)
    return (x, y, w, h), row_y


def tree_table(s, top, widths, headers, rows, row_h=30):
    """A folder tree with two description columns. rows = (depth, name, what, serves, is_folder).

    Folders get a grey band; each file gets a small green square (built in this project)."""
    x0 = 30
    total_w = sum(widths)
    s.parts.append(f'<rect x="{x0}" y="{top}" width="{total_w}" height="{row_h}" fill="#37474f"/>')
    cx = x0
    for head, width in zip(headers, widths):
        raw_text(s, cx + 10, top + 20, head, size=12.5, weight="700", color="#ffffff")
        cx += width
    mids = []
    for i, (depth, name, what, serves, is_folder) in enumerate(rows):
        y = top + row_h * (i + 1)
        band = "#eceff1" if is_folder else ("#ffffff" if i % 2 else "#f7f9fa")
        s.parts.append(f'<rect x="{x0}" y="{y}" width="{total_w}" height="{row_h}" fill="{band}" '
                       f'stroke="#cfd8dc" stroke-width="0.8"/>')
        mid = y + row_h / 2
        mids.append(mid)
        icon_x = x0 + 12 + depth * 22
        if is_folder:
            s.parts.append(f'<path d="M{icon_x},{mid - 5} h5 l2,2 h7 v9 h-14 z" fill="#b0bec5" stroke="#546e7a" '
                           f'stroke-width="1"/>')
        else:
            fill, stroke, _ = STYLE["new"]
            s._use("new")
            s.parts.append(f'<rect x="{icon_x + 1}" y="{mid - 6}" width="12" height="12" rx="2" fill="{fill}" '
                           f'stroke="{stroke}" stroke-width="1.2"/>')
        weight = "700" if (is_folder or depth == 0) else "600"
        raw_text(s, icon_x + 20, mid + 4.5, name, size=12.5, weight=weight)
        warn_if_longer(name, widths[0] - (icon_x + 20 - x0) - 6, 7.0)
        raw_text(s, x0 + widths[0] + 10, mid + 4.5, what, size=12.5, color="#37474f")
        warn_if_longer(what, widths[1] - 16, 6.6)
        raw_text(s, x0 + widths[0] + widths[1] + 10, mid + 4.5, serves, size=12.5, weight="600", color="#1b5e20")
        warn_if_longer(serves, widths[2] - 16, 7.0)
        # Tree line from the parent folder
        if depth > 0:
            parent = max(j for j in range(i) if rows[j][0] == depth - 1)
            vx = x0 + 12 + (depth - 1) * 22 + 7
            s.parts.append(f'<path d="M{vx},{mids[parent] + 7} V{mid} H{icon_x - 2}" fill="none" '
                           f'stroke="#90a4ae" stroke-width="1.2"/>')
    return top + row_h * (len(rows) + 1)


# ------------------------------------------------------------------ 04 data model
def draw_data_model():
    s = Svg(W, 1290, "Data model: the key control rows, the Silver inputs of both SAP systems and the Gold dimensions")

    # Metadata database
    s.container(30, 60, 1180, 250, "sqldb_meta (schema meta)")
    column_map, _ = entity(s, 50, 95, 560, "meta.column_map", [
        "the fields of each Silver table, and which of them form the SAP key;",
        "table_name + column_name is unique (18 seed rows)",
        "seed: KNA1 key MANDT, KUNNR; T005 key MANDT, LAND1; T005T key MANDT, SPRAS, LAND1"], [
        ("column_map_id", "PK", "identity"),
        ("table_name", "", "SAP table: KNA1, T005, T005T"),
        ("column_name", "", "SAP field, for example KUNNR"),
        ("data_type", "", "for example nvarchar(10)"),
        ("is_key", "", "'X' = a field of the SAP primary key"),
        ("column_order", "", "the field's position in the table"),
    ], "new")
    dq_check, _ = entity(s, 640, 95, 550, "meta.dq_check", [
        "one row per check on a Gold table, run by the platform's DQ engine",
        "after the load; check_name + target_table is unique"], [
        ("dq_check_id", "PK", "identity"),
        ("check_name", "", "one of the three rules at the bottom"),
        ("target_table", "FK", "the Gold table: lh_gold.dim_<dimension>"),
        ("severity", "", "stop (fails the run) or warn (reports only)"),
        ("rule_text", "", "the rule in plain words"),
        ("check_sql", "", "Spark SQL that returns the failing rows"),
        ("is_active", "", "1 = the engine runs it"),
    ], "new")

    # Silver: one table per SAP table and system
    s.container(30, 350, 490, 665, "lh_silver (Silver)")
    t005, _ = entity(s, 45, 390, 460, "sys_a_t005, sys_b_t005", [
        "country master T005, one table per system;", "one row per change"], [
        ("source_system", "", "SYS_A or SYS_B"),
        ("valid_from", "", "the day this change row starts"),
        ("MANDT", "", "SAP client: a key field, never in Gold"),
        ("LAND1", "BK", "country code"),
        ("WAERS", "", "currency"),
        ("INTCA", "", "ISO country code"),
    ], "existing")
    t005t, _ = entity(s, 45, 586, 460, "sys_a_t005t, sys_b_t005t", [
        "country names T005T: one row per country,", "language and change"], [
        ("source_system", "", "SYS_A or SYS_B"),
        ("valid_from", "", "the day this change row starts"),
        ("MANDT", "", "SAP client: dropped from the key"),
        ("SPRAS", "", "language: E, D, ES, FR; dropped from the key"),
        ("LAND1", "BK", "country code"),
        ("LANDX", "", "the country name"),
    ], "existing")
    kna1, _ = entity(s, 45, 782, 460, "sys_a_kna1, sys_b_kna1", [
        "customer master KNA1, one table per system;", "one row per change"], [
        ("source_system", "", "SYS_A or SYS_B"),
        ("valid_from", "", "the day this change row starts"),
        ("MANDT", "", "SAP client: a key field, never in Gold"),
        ("KUNNR", "BK", "customer number, leading zeros kept"),
        ("NAME1, ORT01", "", "name, city"),
        ("PSTLZ, LAND1", "", "postcode, country code"),
        ("SPRAS, STCEG", "", "language, VAT number"),
        ("KTOKD, LOEVM", "", "account group, deletion flag"),
    ], "existing")

    # Gold: the two dimensions and their reserved rows
    s.container(650, 350, 570, 715, "lh_gold (Gold)")
    country, country_rows = entity(s, 665, 390, 450, "dim_country", [
        "one row per version of a country,", "plus the -1 and -2 rows"], [
        ("member_key", "MK", "the same on every version of the country"),
        ("version_key", "VK", "new on every version; unique per row"),
        ("CountryCode", "BK", "the code, from T005.LAND1"),
        ("source_system", "", "SYS_A, or SYS_B for a SYS_B-only code"),
        ("WAERS, INTCA", "", "SYS_A wins, SYS_B fills empty fields"),
        ("LANDX", "", "the name: E, then D, then local"),
        ("valid_from", "", "first day of the version"),
        ("valid_to", "", "last day; 9999-12-31 when open"),
        ("is_current", "", "true on the open version"),
    ], "ok")
    s.text(665, 652, ["Reserved rows in both dimensions (member_key = version_key)"], size=12.5, anchor="start",
           bold_first=True)
    s.table(665, 662, [64, 40, 106, 86, 154], [
        ["keys", "code", "name", "CountryKey", "valid"],
        ["-1", "-1", "Not available", "-1", "1900-01-01 to 9999-12-31"],
        ["-2", "-2", "Not assigned", "-2", "1900-01-01 to 9999-12-31"],
    ], size=12, row_kinds=["ok", "ok"])
    customer, customer_rows = entity(s, 665, 785, 450, "dim_customer", [
        "one row per version of a customer,", "plus the -1 and -2 rows"], [
        ("member_key", "MK", "the same on every version of the customer"),
        ("version_key", "VK", "new on every version; unique per row"),
        ("CustomerCode", "BK", "the code, from KNA1.KUNNR"),
        ("source_system", "", "SYS_A, or SYS_B for a SYS_B-only code"),
        ("NAME1 to LOEVM", "", ["the other KNA1 fields but MANDT;", "SYS_A wins, SYS_B fills empty fields"]),
        ("LAND1", "", "the country code, kept next to its key"),
        ("CountryKey", "FK", "member_key of dim_country, or -1 / -2"),
        ("valid_from", "", "first day of the version"),
        ("valid_to", "", "last day; 9999-12-31 when open"),
        ("is_current", "", "true on the open version"),
    ], "ok")

    # Relationships
    s.arrow([(450, bottom(column_map)), (450, t005[1] - 2)], label="is_key flags per SAP table",
            label_at=(458, 338), label_anchor="start")
    s.arrow([(900, bottom(dq_check)), (900, country[1] - 2)], label="target_table",
            label_at=(908, 338), label_anchor="start")
    s.arrow([(505, mid_y(t005)), (663, mid_y(t005))], label="nb_dim_country", label_at=(585, mid_y(t005)))
    s.arrow([(505, mid_y(t005t)), (585, mid_y(t005t)), (585, 560), (663, 560)])
    s.arrow([(505, mid_y(kna1)), (663, mid_y(kna1))], label="nb_dim_customer", label_at=(585, mid_y(kna1)))
    ck, mk = customer_rows["CountryKey"], country_rows["member_key"]
    s.arrow([(1115, ck), (1160, ck), (1160, mk), (1117, mk)], label=["many", "to one"],
            label_at=(1168, (ck + mk) / 2), label_anchor="start")

    # The registered checks
    s.text(30, 1098, ["The 6 seed rows of meta.dq_check: the same three stop rules for each dimension"], size=13,
           anchor="start", bold_first=True)
    s.table(30, 1110, [200, 330, 80, 570], [
        ["check_name", "target_table", "severity", "rule_text (check_sql returns the rows that break it)"],
        ["one_current_version", "lh_gold.dim_customer and lh_gold.dim_country", "stop",
         "Every member has exactly one current version"],
        ["no_gaps_or_overlaps", "lh_gold.dim_customer and lh_gold.dim_country", "stop",
         "Each version starts the day after the previous one ends"],
        ["unique_version_key", "lh_gold.dim_customer and lh_gold.dim_country", "stop", "No two rows share a version key"],
    ], size=12)
    footer(s, 1262, ["Key markers: PK primary key, BK business key (the SAP code), MK member key, VK version key, "
                     "FK points to another table. The dashed frames are where the tables live.",
                     "The same three rules also run inside each dimension notebook during the load (diagram 02)."])
    s.save(OUT / "04_data_model.svg", auto_legend=True)


# ------------------------------------------------------------------ 05 folder map
def draw_folder_map():
    rows = [
        (0, "projects/conformed-dimensions-scd2/", "the project; it runs on its own", "", True),
        (1, "README.md", "what the project shows, its diagrams, how it is tested", "reading", False),
        (1, "diagram.md", "the framework as one Mermaid flowchart", "reading", False),
        (1, "diagrams/", "the eight pictures of the README (01 to 08)", "reading", True),
        (2, "source/diagrams.py", "draws every picture with tools/diagrams/svgkit.py", "", False),
        (1, "fabric/", "the Fabric items, in Fabric git format", "", True),
        (2, "nb_lib_dimensions.Notebook", "shared functions: keys, SCD2, harmonise, texts, -1 / -2, checks",
         "every step, via %run", False),
        (2, "nb_template_dimension.Notebook", "the template: FILL IN blocks, optional blocks, guard, guidance",
         "copied once per dimension", False),
        (2, "nb_dim_country.Notebook", "country dimension from T005 + T005T, text history on",
         "runs 1st: steps 1 to 9", False),
        (2, "nb_dim_customer.Notebook", "customer dimension from KNA1, linked to the country",
         "runs 2nd: steps 1 to 9", False),
        (1, "sql/", "T-SQL for sqldb_meta: the table first, then the seed rows", "", True),
        (2, "01_meta_column_map.sql", "meta.column_map and the key flags of KNA1, T005, T005T", "step 2", False),
        (2, "02_meta_dq_check.sql", "meta.dq_check and the three stop rules for each dimension", "after the load",
         False),
        (1, "data/", "fake SAP-shaped Silver tables, as CSV files", "local tests", True),
        (2, "meta_column_map.csv", "the same 18 rows as the SQL seed", "step 2", False),
        (2, "t005_sys_a.csv, t005_sys_b.csv", "countries of both systems", "steps 3 and 4", False),
        (2, "t005t.csv", "country names of both systems, in E, D, ES and FR", "step 5", False),
        (2, "kna1_sys_a.csv, kna1_sys_b.csv", "customers of both systems", "steps 3 and 4", False),
        (1, "tests/", "pytest on a local Spark session", "local tests", True),
        (2, "dims_sample_data.py", "reads the CSV files, loads the notebooks, builds both dimensions once",
         "all tests", False),
        (2, "test_dims_<topic>.py", "six test modules: what each proves is in diagram 06", "", False),
    ]
    s = Svg(W, 60 + 30 * (len(rows) + 1) + 70, "Folder map: what each folder and file is, and which step it serves")
    end = tree_table(s, 60, [400, 520, 260], ["Folder or file", "What it is", "Serves"], rows)
    footer(s, end + 28, ["Step numbers = the steps one dimension notebook runs, in execution order (diagram 02). "
                         "The country notebook runs first; the customer notebook links to its result.",
                         "Grey rows are folders. \"After the load\" = the platform's DQ engine runs the registered "
                         "checks once both dimensions are written."])
    s.save(OUT / "05_folder_map.svg", auto_legend=True)


# ------------------------------------------------------------------ 06 tests
def draw_tests():
    modules = [
        (["test_dims_keys.py", "keys from control rows, member", "and version keys, guard"],
         ["Keys come from the control table and never change",
          "KNA1 gives KUNNR; T005 and T005T give LAND1 (MANDT and SPRAS dropped)",
          "several key fields left: the code must be declared (T001L: LGORT)",
          "member key: one per shared code, the same on every run, always above 0",
          "a prefix keeps plant 1000 apart: A-1000 and B-1000",
          "leading zeros kept; the CSV equals the SQL seed; the guard stops the template"],
         ["meta_column_map.csv", "and the seed rows in sql/01;", "inline rows: T001L keys,", "plant 1000 in both systems"]),
        (["test_dims_scd2.py", "SCD Type 2 versions", "and the stop checks"],
         ["Versions are back to back, with one current version",
          "no gaps or overlaps; a repeated row or an exact duplicate is not a change",
          "blank and NULL are different values; empty input gives no versions",
          "a conflicting duplicate fails the checks and stops the load",
          "a version back to old values still gets its own version key",
          "the 3 registered SQL checks agree with the notebook and catch a broken copy"],
         ["data/*.csv", "both dimensions built here;", "the queries in sql/02;", "inline KUNNR / ORT01 rows"]),
        (["test_dims_reserved_members.py", "-1 Not available versus", "-2 Not assigned"],
         ["-2 needs evidence from the source; any doubt means -1",
          "optional link: found = its key, blank or NULL = -2, unknown code = -1",
          "a mandatory link never gets -2; a confirmed \"none\" code counts as empty",
          "the code -2 in the source is not a member: it gets -1",
          "both dimensions carry the -1 and -2 rows, valid 1900-01-01 to 9999-12-31",
          "an unknown country only warns: the load goes on"],
         ["kna1_sys_a.csv", "0000100025 (blank country),", "0000100026 (country XX);", "inline countries AT, DE, -1, -2"]),
        (["test_dims_harmonise.py", "two SAP systems, harmonised", "field by field"],
         ["SYS_A wins, SYS_B fills empty fields, version by version",
          "RO keeps RON (SYS_B: ROL); the SYS_B name never replaces the SYS_A name",
          "FR gets EUR from SYS_B; customer 0000100027 gets its name and city",
          "SYS_B fills only from the day it has the value (VAT number from 2021-06-01)",
          "a code in one system keeps that row (CH, 0000100031); fills counted per field",
          "MANDT and KUNNR are never filled; an empty SYS_B changes nothing"],
         ["t005_*.csv, kna1_*.csv", "FR, RO, CH, 0000100023,", "0000100027, 0000100031;", "inline: AT, an empty SYS_B"]),
        (["test_dims_language.py", "which text a member gets"],
         ["Filled first, then E > D > local, then SYS_A before SYS_B",
          "AT: Austria before Österreich; CH: Schweiz before Suisse",
          "ES: España beats a blank English text; PT: German beats a NULL",
          "DE: English from SYS_B beats German from SYS_A; RO: SYS_A wins",
          "two local languages: the lower code wins (BE: FR before NL)",
          "the names here: Austria, Switzerland, Germany, España, France, Romania"],
         ["t005t.csv", "the country names here;", "inline text candidates for", "AT, CH, ES, PT, DE, RO, BE"]),
        (["test_dims_time_slices.py", "master and text history", "on one timeline"],
         ["Versions are cut where the master or the text changes",
          "cuts where either timeline starts; slices that end up the same merge again",
          "a text loaded once adds no cut; a text with no master row is dropped",
          "a member without a text keeps its versions",
          "CZ: Czech Republic until 2022-06-30, then Czechia",
          "HR: a currency change keeps Croatia; CH: texts loaded in 2022 add no version"],
         ["t005_*.csv, t005t.csv", "CZ, HR and CH in the", "built dimension; inline", "master and text rows (XY, ZZ)"]),
    ]
    s = Svg(W, 1235, "How it is tested: each test module, what it proves and the fake data it uses")
    box(s, 30, 60, 560, ["conftest.py (repository root)", "one local SparkSession (UTC); load_notebook runs a notebook's",
                         "local cells and skips the cells marked # fabric-only"], "existing")
    box(s, 650, 60, 560, ["dims_sample_data.py", "reads data/*.csv as Silver (text kept, NULL as NULL, valid_from as a date),",
                          "loads the library into each notebook as %run does, builds both dimensions once"], "new")
    s.text(30, 178, ["Every test module below uses the two shared files above."], size=12, anchor="start",
           color="#37474f")
    for x, head in [(30, "Test module"), (330, "What it proves"), (920, "Fake data it uses")]:
        s.text(x, 210, [head], size=13, anchor="start", bold_first=True)
    top = 225
    for module, proves, data in modules:
        proves_box = box(s, 330, top, 530, proves, "ok")
        module_box = box(s, 30, top, 240, module, "new", h=proves_box[3])
        data_box = box(s, 920, top, 290, data, "existing", h=proves_box[3])
        y = mid_y(proves_box)
        s.arrow([(270, y), (328, y)], label="proves", label_at=(299, y))
        s.arrow([(860, y), (918, y)], label="using", label_at=(889, y))
        top = bottom(proves_box) + 20
    box(s, 30, top + 10, 1180, ["Run from the repository root",
                                ".venv\\Scripts\\python -m pytest projects/conformed-dimensions-scd2/tests"], "plain")
    s.h = int(top + 10 + 50 + 20)
    s.save(OUT / "06_tests.svg", auto_legend=True)


# ------------------------------------------------------------------ 07 harmonise
def draw_harmonise():
    s = Svg(W, 1090, "Two SAP systems, one timeline: SYS_A wins, SYS_B fills empty fields")
    s.text(30, 70, ["For every slice of a member's history and every field (harmonise_systems, fill_from_sys_b)"],
           size=13, anchor="start", bold_first=True)

    align = box(s, 30, 100, 220, ["align_systems", "cuts each member's history", "where either system starts",
                                  "a version: one row per slice"], "new")
    cy1 = mid_y(align)
    s.decision(410, cy1, 230, 110, ["Does SYS_A have", "the member in", "this slice?"])
    s.arrow([(250, cy1), (293, cy1)])
    s.decision(700, cy1, 230, 110, ["Is the SYS_A field", "filled (not NULL,", "not blank)?"])
    s.arrow([(525, cy1), (583, cy1)], label="yes", label_at=(554, cy1))
    take_a = box(s, 900, cy1 - 37, 310, ["Take the SYS_A value", "RO: currency RON (SYS_B has ROL)",
                                         "0000100023: name Contoso Retail"], "ok", h=74)
    s.arrow([(815, cy1), (898, cy1)], label="yes", label_at=(856, cy1))

    cy3 = cy1 + 160
    s.decision(700, cy3, 230, 110, ["Is the SYS_B field", "of this slice", "filled?"])
    s.arrow([(700, cy1 + 55), (700, cy3 - 57)], label="no", label_at=(708, cy1 + 82), label_anchor="start")
    take_b = box(s, 900, cy3 - 37, 310, ["Take the SYS_B value", "FR: currency EUR",
                                         "0000100027: Northwind Supply, Lyon"], "ok", h=74)
    s.arrow([(815, cy3), (898, cy3)], label="yes", label_at=(856, cy3))
    keep = box(s, 900, cy3 + 75, 310, ["Keep what SYS_A sent", "blank stays blank, NULL stays NULL",
                                       "0000100025: city NULL, postcode blank"], "ok", h=74)
    s.arrow([(700, cy3 + 55), (700, mid_y(keep)), (898, mid_y(keep))], label="no",
            label_at=(708, cy3 + 82), label_anchor="start")

    only_b = box(s, 295, cy1 + 105, 230, ["Take the SYS_B row", "source_system = SYS_B", "CH, customer 0000100031"],
                 "ok", h=74)
    s.arrow([(410, cy1 + 55), (410, only_b[1] - 2)], label="no", label_at=(418, cy1 + 80), label_anchor="start")
    box(s, 30, 240, 220, ["source_system", "stays SYS_A whenever", "SYS_A has the member,", "even when a field",
                          "came from SYS_B"], "plain")

    note_y = bottom(keep) + 30
    s.text(30, note_y, ["After the pick, slices where nothing changed merge back into one version "
                        "(merge_unchanged_versions). Keys and technical fields (KUNNR, MANDT) are never filled "
                        "from the other system.",
                        "This rule is for codes that mean the same in both systems. Codes with a different meaning "
                        "per system (plants) are kept apart as A-1000 and B-1000 instead (optional block A)."],
           size=12, anchor="start", color="#37474f")

    # Before and after, for two customers
    t = note_y + 50
    s.text(30, t, ["Before: customer change rows in lh_silver.sys_a_kna1 and sys_b_kna1 (some fields left out)"],
           size=13, anchor="start", bold_first=True)
    before_h = s.table(30, t + 12, [100, 90, 100, 160, 70, 120, 540], [
        ["source_system", "valid_from", "KUNNR", "NAME1", "ORT01", "STCEG", "What the row brings"],
        ["SYS_A", "2021-01-01", "0000100023", "Contoso Retail", "Vienna", "(blank)", "the first version; no VAT number"],
        ["SYS_B", "2021-06-01", "0000100023", "Contoso Retail GmbH", "Vienna", "ATU00000001",
         "SYS_B starts a version here, so the history gets a new slice"],
        ["SYS_A", "2023-05-01", "0000100023", "Contoso Retail", "Graz", "(blank)", "moved to Graz"],
        ["SYS_A", "2024-09-01", "0000100023", "Contoso Retail", "Vienna", "(blank)", "back to Vienna"],
        ["SYS_A", "2022-01-01", "0000100027", "(blank)", "NULL", "(blank)", "name, city and VAT number missing"],
        ["SYS_B", "2022-01-01", "0000100027", "Northwind Supply", "Lyon", "FR00000000001", "SYS_B has them"],
    ], size=12, row_kinds=["existing"] * 6)
    after_top = t + 12 + before_h + 50
    s.arrow([(620, t + 12 + before_h), (620, after_top - 2)], label="harmonise_systems",
            label_at=(630, t + 12 + before_h + 30), label_anchor="start")
    s.text(30, after_top - 10, ["After: lh_gold.dim_customer"], size=13, anchor="start", bold_first=True)
    after_h = s.table(30, after_top, [100, 90, 90, 120, 70, 120, 100, 490], [
        ["CustomerCode", "valid_from", "valid_to", "NAME1", "ORT01", "STCEG", "source_system", "Why"],
        ["0000100023", "2021-01-01", "2021-05-31", "Contoso Retail", "Vienna", "(blank)", "SYS_A",
         "SYS_B has no value yet on these days"],
        ["0000100023", "2021-06-01", "2023-04-30", "Contoso Retail", "Vienna", "ATU00000001", "SYS_A",
         "VAT number filled from SYS_B; the name stays SYS_A's"],
        ["0000100023", "2023-05-01", "2024-08-31", "Contoso Retail", "Graz", "ATU00000001", "SYS_A",
         "the SYS_B value is still valid, so it still fills"],
        ["0000100023", "2024-09-01", "9999-12-31", "Contoso Retail", "Vienna", "ATU00000001", "SYS_A",
         "the current version"],
        ["0000100027", "2022-01-01", "9999-12-31", "Northwind Supply", "Lyon", "FR00000000001", "SYS_A",
         "every empty field filled; the row stays SYS_A's"],
    ], size=12, row_kinds=["ok"] * 5)
    s.h = int(after_top + after_h + 20)
    s.save(OUT / "07_harmonise.svg", auto_legend=True)


# ------------------------------------------------------------------ 08 text language
def draw_text_language():
    s = Svg(W, 1100, "Which name a country gets: filled first, then English, German, local; SYS_A before SYS_B")
    s.container(30, 60, 580, 735, "add_text in nb_dim_country (optional block B)")
    x, w, cx, gap = 50, 340, 220, 28
    steps = [
        ["build_scd2_versions", "one timeline per country, language and system", "(LAND1 + SPRAS + source_system)"],
        ["Keep today's texts", "only the current version of each text", "takes part in the pick"],
        ["pick_preferred_text", "orders the candidates, keeps the first:", "a. a filled text before an empty one",
         "b. language E, then D, then any other", "c. two other languages: the lower code", "d. SYS_A before SYS_B"],
    ]
    rects, top = [], 100
    for n, lines in enumerate(steps, start=1):
        rect = box(s, x, top, w, lines, "new")
        badge(s, x, top, str(n))
        if rects:
            s.arrow([(cx, bottom(rects[-1])), (cx, top - 2)])
        rects.append(rect)
        top = bottom(rect) + gap
    dec_cy = top + 50
    s.arrow([(cx, bottom(rects[-1])), (cx, dec_cy - 50 - 2)])
    s.decision(cx, dec_cy, 240, 100, ["keep_text_history?", "(True in this", "notebook)"])
    hist = box(s, x, dec_cy + 50 + gap, w, ["history_of_preferred_text", "every version of the picked language",
                                            "and system; the first one is moved", "back to 1900-01-01"], "new")
    badge(s, x, hist[1], "4")
    s.arrow([(cx, dec_cy + 50), (cx, hist[1] - 2)], label="yes", label_at=(cx + 8, dec_cy + 50 + gap / 2 + 4),
            label_anchor="start")
    slices = box(s, x, bottom(hist) + gap, w, ["slice_master_and_text", "cuts the country's versions where the",
                                               "master or the name changes; slices", "that end up the same merge"],
                 "new")
    badge(s, x, slices[1], "5")
    s.arrow([(cx, bottom(hist)), (cx, slices[1] - 2)])
    today = box(s, 425, dec_cy - 50, 170, ["Today's name", "on every version;", "no new versions"], "new", h=100)
    s.arrow([(cx + 120, dec_cy), (423, dec_cy)], label="no", label_at=(380, dec_cy))

    # The picks in the sample data
    s.text(640, 78, ["The pick for each country in data/t005t.csv"], size=13, anchor="start", bold_first=True)
    s.table(640, 90, [58, 196, 100, 216], [
        ["LAND1", "Candidates (language, system)", "Picked", "Why"],
        ["AT", ["E, SYS_A: Austria", "D, SYS_A: Österreich"], "Austria", ["English first"]],
        ["DE", ["D, SYS_A: Deutschland", "E, SYS_B: Germany"], "Germany", ["English beats German,", "even from SYS_B"]],
        ["ES", ["E, SYS_A: (blank)", "ES, SYS_A: España"], "España", ["a filled text beats", "an empty one"]],
        ["FR", ["FR, SYS_A: France"], "France", ["only the local language"]],
        ["RO", ["E, SYS_A: Romania", "E, SYS_B: Rumania"], "Romania", ["same language:", "SYS_A first"]],
        ["CH", ["E, SYS_B: Switzerland", "D, SYS_B: Schweiz"], "Switzerland", ["English first; CH is", "in SYS_B only"]],
    ], size=12)
    box(s, 640, 440, 570, ["Why the first text version is moved back to 1900-01-01",
                           "a name first loaded on 2022-06-01 (CH) describes the country's whole",
                           "history; without the move, the versions before that day would get",
                           "no name, and the load would invent a new version"], "plain")
    box(s, 640, 560, 570, ["Why history is on in this notebook",
                           "by default a SAP text is today's text; the business asked for the",
                           "country name as it was at the time, so a renamed country gets a",
                           "new version on the day of the new name"], "plain")

    # Text history in dim_country
    t = 825
    s.text(30, t, ["With text history: lh_gold.dim_country for CZ, HR and CH"], size=13, anchor="start",
           bold_first=True)
    table_h = s.table(30, t + 12, [96, 96, 96, 70, 130, 692], [
        ["CountryCode", "valid_from", "valid_to", "WAERS", "LANDX", "Why"],
        ["CZ", "2020-01-01", "2022-06-30", "CZK", "Czech Republic",
         "the first name (from 2021-01-01) is moved back to 1900-01-01, so it also names the master from 2020"],
        ["CZ", "2022-07-01", "9999-12-31", "CZK", "Czechia", "renamed: the name change cuts a new version"],
        ["HR", "2020-01-01", "2022-12-31", "HRK", "Croatia", "a master change (currency) cuts; the name stays"],
        ["HR", "2023-01-01", "9999-12-31", "EUR", "Croatia", "the current version"],
        ["CH", "2020-01-01", "9999-12-31", "CHF", "Switzerland", "names first loaded on 2022-06-01 add no version"],
    ], size=12, row_kinds=["ok"] * 5)
    s.h = int(t + 12 + table_h + 50)
    footer(s, t + 12 + table_h + 28, ["Numbers = execution order. The letters a to d are the order of the pick "
                                      "rules, not steps. The customer dimension has no text block: KNA1 has no "
                                      "text table of its own."])
    s.save(OUT / "08_text_language.svg", auto_legend=True)

if __name__ == "__main__":
    draw_framework()
    draw_build_steps()
    draw_scd2_and_members()
    draw_data_model()
    draw_folder_map()
    draw_tests()
    draw_harmonise()
    draw_text_language()
    print("Wrote the SVG files to", OUT)
