"""
Draws every docs/diagrams/*.mmd again as a .png, with one style (docs/diagrams/mermaid.json).

    python scripts/render_diagrams.py             # all diagrams
    python scripts/render_diagrams.py er_part1    # only these

Needs Node.js (npx downloads mermaid-cli the first time) and the Playwright Chromium from
requirements-dev.txt (`python -m playwright install chromium`). For each picture it prints how big the
text is when the picture is printed 15 cm wide (or at most 22 cm high) in the A4 report.
"""
import os
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from playwright.sync_api import sync_playwright

DIR = Path(__file__).resolve().parent.parent / "docs" / "diagrams"
SCALE = 2
FONT_PX = 16  # fontSize in mermaid.json
MIN_PT = 7.5


# Same optional system-library folder as e2e/conftest.py (Chromium on no-sudo Linux setups).
_extra_libs = Path.home() / ".local/pwlibs/root/usr/lib/x86_64-linux-gnu"
if _extra_libs.is_dir():
    os.environ["LD_LIBRARY_PATH"] = f"{_extra_libs}:{os.environ.get('LD_LIBRARY_PATH', '')}"


def render(source):
    target = source.with_suffix(".png")
    subprocess.run(["npx", "-y", "@mermaid-js/mermaid-cli@11.4.2", "-i", str(source), "-o", str(target),
                    "-c", str(DIR / "mermaid.json"), "-b", "white", "-w", "2400", "-s", str(SCALE), "-q"], check=True)
    width, height = struct.unpack(">II", target.read_bytes()[16:24])
    cm = min(15, 22 * width / height)
    points = FONT_PX / (width / SCALE) * cm / 2.54 * 72
    return f"{target.name:26} {width:5} x {height:5}  {cm:4.1f} cm wide  text {points:4.1f} pt" + (
        "  TOO SMALL" if points < MIN_PT else "")


if __name__ == "__main__":
    with sync_playwright() as pw:
        os.environ["PUPPETEER_EXECUTABLE_PATH"] = pw.chromium.executable_path
    names = sys.argv[1:]
    sources = [DIR / f"{n}.mmd" for n in names] if names else sorted(DIR.glob("*.mmd"))
    with ThreadPoolExecutor(3) as pool:
        for line in pool.map(render, sources):
            print(line)
