from pathlib import Path
from scripts import generate_presentation as gp
from scripts import generate_charts as gc

ROOT = Path(__file__).resolve().parents[1]


def test_presentation_contract(monkeypatch):
    monkeypatch.setattr(gp, 'collected_tests', lambda root: 1234)
    slides = gp.build_slides(ROOT)
    assert len(slides) == 21
    assert 0 < sum(s['dur'] for s in slides) <= 300
    expected_titles = [
        "AI Eval: Deterministic Code-Graded Benchmark",
        "What This Eval Answers",
        "A Task and How It Is Graded",
        "Two Ways a Model Fails",
        "Score by Model & Overall Leaderboard",
        "Executive Leaderboard & Efficiency Scorecard",
        "Score by Suite",
        "Token Consumption",
        "Average Cost per Trial",
        "Execution Time per Trial",
        "Failure Mode Taxonomy & The Oracle Hallucination Trap",
        "Benchmark Matrix",
        "Score by Model and Task",
        "Bilateral Oracle Verification (Grader Meta-Evaluation)",
        "Cost-Accuracy-Latency Pareto Frontier",
        "Deterministic Reliability Across Trials",
        "Domain Specialization & Suite Scores",
        "Cost",
        "Total Cost by Model Family",
        "Test-Time Compute Scaling & Overthinking Collapse",
        "Task Difficulty Spectrum & IRT Discrimination",
    ]
    assert [s['title'] for s in slides] == expected_titles
    assert all(s['notes'].strip() for s in slides)

    # Slide 1 hero contract
    slide1 = slides[0]['body']
    assert "micro1 Eval Hackathon submission" in slide1
    assert "AI Eval: Software" in slide1
    assert "Code-graded evaluation of LLMs on Async Backends, CI/CD Gates, Robotics and Terraform" in slide1
    entries = gc.load(ROOT)
    assert gc.fmt_usd(sum(e["cost"] for e in entries)) in slide1
    assert f"total API spend to evaluate {len(entries)} model entries on 41 tasks" in slide1

    # Slide 2 Bilateral Oracle Verification contract
    slide2 = slides[13]
    slide2_text = slide2['title'] + " " + slide2['body'] + " " + slide2['notes']
    assert "Zero False-Positive / Zero False-Negative" in slide2_text
    assert "20-run repeatability check" in slide2_text
    assert "solution.py" in slide2_text
    assert "wrong_" in slide2_text
    assert "alt_" in slide2_text
    assert "Python 3.11" in slide2_text
    assert "semantic state equivalence" in slide2_text.lower() or "semantic equivalence" in slide2_text.lower()

    html = gp.page_html(slides)
    assert 'Play' in html
    assert 'location.hash' in html
    assert gp.MICRO1_LOGO[2] in html
    assert 'Total:' in gp.script_md(slides)


def test_gallery_links_to_presentation():
    html = gc.page({name: '<svg></svg>' for name in gc.ORDER + gc.APPENDIX})
    assert 'href="presentation.html"' in html
