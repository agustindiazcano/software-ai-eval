#!/usr/bin/env python3
"""Render the README charts from docs/charts/*.svg to PNG captures (dark and light) in docs/charts/png/.

Development tool: needs Playwright with Chromium (Apache-2.0), which is not a runtime dependency of the eval.
The SVG files stay the source; the PNGs are what the README shows, so they render the same on every viewer.

  python scripts/render_chart_pngs.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README_CHARTS = [
    "leaderboard.svg", "hero.svg", "scorecard.svg", "pareto_frontier.svg", "reliability_gap.svg",
    "domain_and_difficulty.svg", "compute_scaling.svg", "failure_taxonomy_and_funnel.svg", "heatmap.svg",
]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--charts", default="docs/charts")
    ap.add_argument("--scale", type=float, default=1.5, help="device scale factor (1.5 gives 2100 px wide captures)")
    a = ap.parse_args(argv)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright is not installed: pip install playwright && playwright install chromium", file=sys.stderr)
        return 2
    base = ROOT / a.charts
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 1000}, device_scale_factor=a.scale)
        for theme, sub in (("dark", ""), ("light", "light")):
            out = base / "png" / sub
            out.mkdir(parents=True, exist_ok=True)
            for name in README_CHARTS:
                svg = (base / sub / name) if sub else (base / name)
                page.goto(svg.as_uri())
                page.wait_for_timeout(150)
                page.locator("svg").first.screenshot(path=str(out / name.replace(".svg", ".png")))
                print("wrote", (out / name.replace(".svg", ".png")).relative_to(ROOT).as_posix(), f"({theme})")
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
