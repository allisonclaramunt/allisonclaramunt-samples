"""Draw the diagrams of the conformed-dimensions-scd2 sample as SVG files.

    python samples/conformed-dimensions-scd2/diagrams/source/diagrams.py
    python tools/diagrams/render_png.py samples/conformed-dimensions-scd2/diagrams/*.svg

Writes 01_framework.svg, 02_build_steps.svg and 03_scd2_and_members.svg next to this folder.
Colours, rules and the checklist: tools/diagrams/README.md.
"""
import sys
from pathlib import Path

# samples/<name>/diagrams/source/diagrams.py -> parents[4] is the repository root
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools" / "diagrams"))

from svgkit import FONT, Svg  # noqa: E402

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
    s = Svg(W, 700, "Conformed Gold dimensions: two SAP systems, one template, one shared library")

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
                                    "this sample"], "existing")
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


if __name__ == "__main__":
    draw_framework()
    draw_build_steps()
    draw_scd2_and_members()
    print("Wrote the SVG files to", OUT)
