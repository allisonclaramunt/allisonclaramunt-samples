"""svgkit: draw clear flow diagrams as SVG files, in plain Python (no other package needed).

Shapes: box, db (cylinder), decision (diamond), container (dashed frame), arrow, text, tag, legend.
Every shape takes a `kind` that sets its colours: new, changed, existing, error, ok, actor, plain.
How to use it, the rules and the checklist: tools/diagrams/README.md (in this repository).

    from svgkit import Svg
    s = Svg(1240, 600, "Title of the diagram")
    s.box(100, 80, 300, 60, ["Bold first line", "second line"], kind="new", tag="new")
    s.arrow([(250, 140), (250, 200)], label="yes")
    s.legend(100, 570, items=("new", "existing"))
    s.save("diagrams/01_example.svg")
"""
from html import escape

FONT = "Segoe UI, Arial, sans-serif"
DECISION = ("#fffde7", "#f9a825", "#5d4300")

STYLE = {  # kind: (fill, stroke, text)
    "new":       ("#e8f5e9", "#2e7d32", "#1b5e20"),
    "changed":   ("#fff3e0", "#ef6c00", "#8a3c00"),
    "existing":  ("#eceff1", "#546e7a", "#263238"),
    "error":     ("#ffebee", "#c62828", "#8e1b1b"),
    "ok":        ("#e3f2fd", "#1565c0", "#0d3c78"),
    "actor":     ("#f3e5f5", "#6a1b9a", "#4a148c"),
    "plain":     ("#ffffff", "#90a4ae", "#263238"),
}
TAG_TEXT = {"new": "NEW", "changed": "CHANGED", "existing": "UNCHANGED"}

# The one meaning of every colour, used by every legend. Order = the order in every legend.
LEGEND_NAMES = {"new": "Built in this project", "changed": "Changes on every run", "existing": "Source or platform item",
                "error": "Failure path", "ok": "Result / output", "actor": "Person",
                "decision": "Decision (yes / no)", "plain": "Note"}


class Svg:
    def __init__(self, w, h, title):
        self.w, self.h, self.parts = w, h, []
        self.used = []  # colours used, for the automatic legend (save(..., auto_legend=True))
        self.parts.append(
            f'<text x="{w/2}" y="30" text-anchor="middle" font-family="{FONT}" font-size="20" '
            f'font-weight="700" fill="#263238">{escape(title)}</text>')

    # -------------------------------------------------------------- text
    def text(self, x, y, lines, size=13, color="#263238", anchor="middle", bold_first=False, line_h=None):
        line_h = line_h or size + 5
        for i, line in enumerate(lines):
            weight = "700" if (bold_first and i == 0) else "400"
            self.parts.append(
                f'<text x="{x}" y="{y + i*line_h}" text-anchor="{anchor}" font-family="{FONT}" '
                f'font-size="{size}" font-weight="{weight}" fill="{color}">{escape(line)}</text>')

    def _lines_block(self, x, y, w, h, lines, color, size, bold_first):
        line_h = size + 5
        total = len(lines) * line_h
        top = y + (h - total) / 2 + size
        self.text(x + w/2, top, lines, size=size, color=color, bold_first=bold_first, line_h=line_h)

    # -------------------------------------------------------------- table
    def table(self, x, y, col_widths, rows, size=12, row_kinds=None, pad=8, header=True):
        """A grid of cells. rows = list of rows; a cell is a text or a list of lines.
        The first row is the header (dark) when header=True. row_kinds colours body rows (kind per row).
        Returns the total height."""
        line_h = size + 5
        cy = y
        for r, row in enumerate(rows):
            cells = [c if isinstance(c, list) else [c] for c in row]
            h = max(len(c) for c in cells) * line_h + 2 * pad
            is_head = header and r == 0
            if is_head:
                fill, stroke, color = "#37474f", "#37474f", "#ffffff"
            else:
                kind = (row_kinds or {}).get(r - (1 if header else 0), "plain") if isinstance(row_kinds, dict) \
                    else (row_kinds[r - (1 if header else 0)] if row_kinds else "plain")
                fill, stroke, color = STYLE[kind]
                if kind != "plain":
                    self._use(kind)
                if kind == "plain":
                    fill = "#ffffff" if r % 2 else "#f7f9fa"
            cx = x
            for c, (cell, cw) in enumerate(zip(cells, col_widths)):
                self.parts.append(f'<rect x="{cx}" y="{cy}" width="{cw}" height="{h}" fill="{fill}" '
                                  f'stroke="#b0bec5" stroke-width="1"/>')
                weight_first = is_head or c == 0
                for i, line in enumerate(cell):
                    weight = "700" if (is_head or (c == 0 and i == 0)) else "400"
                    self.parts.append(
                        f'<text x="{cx + pad}" y="{cy + pad + size + i*line_h - 2}" text-anchor="start" '
                        f'font-family="{FONT}" font-size="{size}" font-weight="{weight}" fill="{color}">{escape(line)}</text>')
                cx += cw
            cy += h
        return cy - y

    # -------------------------------------------------------------- a column of boxes joined by arrows
    def column(self, cx, y, w, items, gap=34, size=12.5):
        """Stack boxes centred on cx, top to bottom, each joined to the next by an arrow.
        items = list of dicts: lines, kind="existing", tag=None, h=None, label=None (label of the arrow INTO it).
        Returns the list of (x, y, w, h) of the boxes."""
        rects, top = [], y
        for n, it in enumerate(items):
            lines = it["lines"]
            h = it.get("h") or len(lines) * (size + 5) + 22
            x = cx - w / 2
            if n:
                prev = rects[-1]
                self.arrow([(cx, prev[1] + prev[3]), (cx, top - 2)], label=it.get("label"),
                           label_at=(cx + 10, prev[1] + prev[3] + gap / 2 + 4) if it.get("label") else None,
                           label_anchor="start")
            rects.append(self.box(x, top, w, h, lines, kind=it.get("kind", "existing"), tag=it.get("tag"), size=size))
            top += h + gap
        return rects

    # -------------------------------------------------------------- shapes
    def box(self, x, y, w, h, lines, kind="existing", tag=None, size=13, bold_first=True, rx=8):
        fill, stroke, color = STYLE[kind]
        self._use(kind)
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
                          f'stroke="{stroke}" stroke-width="1.6"/>')
        self._lines_block(x, y, w, h, lines, color, size, bold_first)
        if tag:
            self.tag(x + w - 8, y - 9, tag)
        return (x, y, w, h)

    def tag(self, right_x, y, kind):
        label = TAG_TEXT[kind]
        fill, stroke, color = STYLE[kind]
        tw = len(label) * 7.2 + 14
        self.parts.append(f'<rect x="{right_x - tw}" y="{y}" width="{tw}" height="18" rx="9" fill="{stroke}"/>')
        self.parts.append(f'<text x="{right_x - tw/2}" y="{y + 13}" text-anchor="middle" font-family="{FONT}" '
                          f'font-size="10.5" font-weight="700" fill="#ffffff">{label}</text>')

    def container(self, x, y, w, h, title, kind="plain", title_x=None):
        fill, stroke, color = STYLE[kind]
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="#fafafa" '
                          f'stroke="{stroke}" stroke-width="1.4" stroke-dasharray="6 4"/>')
        self.text(title_x or x + 14, y + 20, [title], size=12.5, color="#455a64", anchor="start", bold_first=True)

    def db(self, x, y, w, h, lines, kind="existing", tag=None, size=13):
        fill, stroke, color = STYLE[kind]
        self._use(kind)
        e = 10
        self.parts.append(
            f'<path d="M{x},{y+e} A{w/2},{e} 0 0,1 {x+w},{y+e} L{x+w},{y+h-e} A{w/2},{e} 0 0,1 {x},{y+h-e} Z" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
        self.parts.append(f'<path d="M{x},{y+e} A{w/2},{e} 0 0,0 {x+w},{y+e}" fill="none" stroke="{stroke}" stroke-width="1.6"/>')
        self._lines_block(x, y + 8, w, h - 8, lines, color, size, True)
        if tag:
            self.tag(x + w - 8, y - 9, tag)
        return (x, y, w, h)

    def decision(self, cx, cy, w, h, lines, size=12.5):
        fill, stroke, color = DECISION
        self._use("decision")
        pts = f"{cx},{cy-h/2} {cx+w/2},{cy} {cx},{cy+h/2} {cx-w/2},{cy}"
        self.parts.append(f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
        line_h = size + 4
        top = cy - (len(lines) * line_h) / 2 + size - 1
        self.text(cx, top, lines, size=size, color=color, line_h=line_h)

    # -------------------------------------------------------------- arrows
    def arrow(self, points, label=None, label_at=None, dashed=False, color="#455a64", label_anchor="middle",
              label_dy=-6):
        d = "M" + " L".join(f"{px},{py}" for px, py in points)
        dash = ' stroke-dasharray="5 4"' if dashed else ""
        self.parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.6"{dash} '
                          f'marker-end="url(#arrow)"/>')
        if label:
            if label_at is None:
                (x1, y1), (x2, y2) = points[0], points[1]
                label_at = ((x1 + x2) / 2, (y1 + y2) / 2)
            lines = label if isinstance(label, list) else [label]
            lx, ly = label_at
            for i, line in enumerate(lines):
                tw = len(line) * 6.6 + 8
                bx = lx - tw/2 if label_anchor == "middle" else (lx - 4 if label_anchor == "start" else lx - tw + 4)
                self.parts.append(f'<rect x="{bx}" y="{ly + label_dy - 12 + i*16}" width="{tw}" height="16" '
                                  f'fill="#ffffff" opacity="0.92"/>')
                self.text(lx, ly + label_dy + i*16, [line], size=11.5, color=color, anchor=label_anchor)

    # -------------------------------------------------------------- legend
    def _use(self, kind):
        if kind not in self.used:
            self.used.append(kind)

    def legend(self, x, y, items=("new", "changed", "existing", "error")):
        cx = x
        for kind in items:
            if kind == "decision":
                fill, stroke, _ = DECISION
                self.parts.append(f'<polygon points="{cx+8},{y-1} {cx+17},{y+8} {cx+8},{y+17} {cx-1},{y+8}" '
                                  f'fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
            else:
                fill, stroke, _ = STYLE[kind]
                self.parts.append(f'<rect x="{cx}" y="{y}" width="16" height="16" rx="3" fill="{fill}" '
                                  f'stroke="{stroke}" stroke-width="1.6"/>')
            self.text(cx + 22, y + 13, [LEGEND_NAMES[kind]], size=12, anchor="start", color="#37474f")
            cx += 34 + len(LEGEND_NAMES[kind]) * 6.3

    def save(self, path, auto_legend=False):
        """auto_legend=True adds a strip at the bottom with the meaning of every colour the picture uses,
        always with the same words and in the same order (LEGEND_NAMES)."""
        if auto_legend and self.used:
            items = [k for k in LEGEND_NAMES if k in self.used]
            self.text(30, self.h + 20, ["Colours:"], size=12, anchor="start", color="#37474f", bold_first=True)
            self.legend(95, self.h + 7, items=items)
            self.h += 40
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                f'viewBox="0 0 {self.w} {self.h}">'
                '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" '
                'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#455a64"/></marker></defs>'
                f'<rect width="{self.w}" height="{self.h}" fill="#ffffff"/>')
        with open(path, "w", encoding="utf-8") as f:
            f.write(head + "\n".join(self.parts) + "</svg>")
