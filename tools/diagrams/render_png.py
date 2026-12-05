# -*- coding: utf-8 -*-
"""Render SVG diagrams to PNG with Microsoft Edge (headless), so they can be looked at before they are used.

The PNG files go to a preview folder in the system temp folder, never next to the documents.
The size of each picture is read from the width and height of the SVG itself.

    python tools/diagrams/render_png.py projects/metadata-driven-file-ingestion/diagrams/01_overview.svg
    python tools/diagrams/render_png.py projects/*/diagrams/*.svg
"""
import glob
import re
import subprocess
import sys
import tempfile
from pathlib import Path

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]
PREVIEW_DIR = Path(tempfile.gettempdir()) / "diagram_previews"


def find_edge():
    for path in EDGE_CANDIDATES:
        if Path(path).exists():
            return path
    sys.exit("Microsoft Edge was not found; it is needed to render the PNG previews.")


def svg_size(svg_path):
    """Width and height from the <svg ...> tag."""
    head = svg_path.read_text(encoding="utf-8")[:500]
    width = re.search(r'width="(\d+)"', head)
    height = re.search(r'height="(\d+)"', head)
    if not (width and height):
        sys.exit(f"{svg_path}: no width/height in the <svg> tag")
    return int(width.group(1)), int(height.group(1))


def render(edge, svg_path):
    width, height = svg_size(svg_path)
    png_path = PREVIEW_DIR / (svg_path.stem + ".png")
    subprocess.run([edge, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    f"--window-size={width},{height}", f"--screenshot={png_path}", svg_path.resolve().as_uri()],
                   capture_output=True, timeout=120)
    if not png_path.exists():
        sys.exit(f"{svg_path}: the PNG was not written")
    print(f"{svg_path} -> {png_path}  ({width} x {height})")


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: render_png.py <file.svg> [more.svg ...]   (wildcards allowed)")
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    edge = find_edge()
    paths = [Path(p) for arg in sys.argv[1:] for p in (glob.glob(arg) or [arg])]
    for svg_path in paths:
        render(edge, svg_path)
    print(f"DONE - open the PNG files in {PREVIEW_DIR} and go through the checklist (tools/diagrams/README.md)")


if __name__ == "__main__":
    main()
