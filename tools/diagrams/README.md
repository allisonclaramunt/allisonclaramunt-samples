# Diagrams

Every sample's diagrams are drawn in plain Python as SVG files, with `svgkit.py` (no other package needed).

| File | What it is |
|---|---|
| `svgkit.py` | Boxes, databases, decisions, frames, arrows, tables and a legend |
| `render_png.py` | PNG previews with Microsoft Edge (headless), written to the temp folder `diagram_previews` |
| `projects/<name>/diagrams/source/diagrams.py` | The script that draws that sample's diagrams |

```
python projects/<name>/diagrams/source/diagrams.py     # writes projects/<name>/diagrams/*.svg
python tools/diagrams/render_png.py projects/<name>/diagrams/*.svg
```

## Colours (the same in every diagram)

| kind | Colour | Means |
|---|---|---|
| `new` | green | Built in this sample |
| `changed` | orange | Changes on every run (logs, snapshots) |
| `existing` | grey | Source or platform item the sample relies on |
| `ok` | blue | Result or output |
| `error` | red | Failure path |
| `actor` | purple | A person |
| decision | yellow diamond | A yes / no decision |

## Rules

- One idea per diagram; 1240 px wide; title at the top; legend at the bottom with only the kinds used.
- Process diagrams number their steps in execution order and frame the steps each pipeline runs.
- First line of a box = the item's name (bold); the next lines say what it does.

## Checklist

1. Every text stays inside its box; nothing is cut at the edge.
2. No arrow crosses a text, a box title or a frame title.
3. No two labels overlap; every label sits next to its own arrow.
4. Every arrow starts and ends on the edge of a box; its direction is clear.
5. Every decision has a label on each way out.
6. Colours follow the table above; the legend shows exactly the kinds used.
7. Someone who has not read the code understands the picture: what runs, in which order, what happens when it fails.
