from pathlib import Path
from scripts import generate_presentation as gp
from scripts import generate_charts as gc

ROOT = Path(__file__).resolve().parents[1]


def test_presentation_contract(monkeypatch):
    monkeypatch.setattr(gp, 'collected_tests', lambda root: 1234)
    slides = gp.build_slides(ROOT)
    assert len(slides) == 8
    assert sum(s['dur'] for s in slides) == 300
    expected_titles = [
        "AI Eval: Deterministic Code-Graded Benchmark",
        "Executive Leaderboard & Efficiency Scorecard",
        "Cost-Accuracy-Latency Pareto Frontier",
        "Deterministic Reliability Across Trials",
        "Domain Specialization & Task Discrimination",
        "Test-Time Compute Scaling & Overthinking Collapse",
        "Failure Mode Taxonomy & The Oracle Hallucination Trap",
        "Benchmark Matrix & Key Takeaways",
    ]
    assert [s['title'] for s in slides] == expected_titles
    assert all(s['notes'].strip() for s in slides)
    html = gp.page_html(slides)
    assert 'Play' in html
    assert 'location.hash' in html
    assert gp.MICRO1_LOGO[2] in html
    assert 'Total:' in gp.script_md(slides)


def test_gallery_links_to_presentation():
    html = gc.page({name: '<svg></svg>' for name in gc.ORDER})
    assert 'href="presentation.html"' in html
