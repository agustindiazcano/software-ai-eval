from pathlib import Path
from scripts import generate_presentation as gp
from scripts import generate_charts as gc

ROOT = Path(__file__).resolve().parents[1]


def test_presentation_contract(monkeypatch):
    monkeypatch.setattr(gp, 'collected_tests', lambda root: 1234)
    slides = gp.build_slides(ROOT)
    assert len(slides) == 17
    assert sum(s['dur'] for s in slides) == 300
    expected_titles = [
        "AI Eval: Deterministic Code-Graded Benchmark",
        "Bilateral Oracle Verification (Grader Meta-Evaluation)",
        "Executive Leaderboard & Efficiency Scorecard",
        "Cost-Accuracy-Latency Pareto Frontier",
        "Deterministic Reliability Across Trials",
        "Score by Model & Overall Leaderboard",
        "Score by Suite",
        "Domain Specialization & Suite Scores",
        "Cost",
        "Average Cost per Trial",
        "Total Cost by Model Family",
        "Token Consumption",
        "Execution Time per Trial",
        "Test-Time Compute Scaling & Overthinking Collapse",
        "Task Difficulty Spectrum & IRT Discrimination",
        "Failure Mode Taxonomy & The Oracle Hallucination Trap",
        "Benchmark Matrix & Key Takeaways",
    ]
    assert [s['title'] for s in slides] == expected_titles
    assert all(s['notes'].strip() for s in slides)

    # Slide 1 hero contract
    slide1 = slides[0]['body']
    assert "micro1 Eval Hackathon submission" in slide1
    assert "AI Eval: Software" in slide1
    assert "Code-graded evaluation of LLMs on Async Backends, CI/CD Gates, Robotics and Terraform" in slide1
    assert "$67.93" in slide1
    assert "total API spend to evaluate 14 model entries on 41 tasks" in slide1

    # Slide 2 Bilateral Oracle Verification contract
    slide2 = slides[1]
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
