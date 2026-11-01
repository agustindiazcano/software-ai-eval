import json

from scripts import select_transcripts as st


def make(root, model, domain, task, trial, passed, status="ok"):
    rel = f"{model}/{domain}/{task}/trial_{trial}.txt"
    path = root / "transcripts" / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"transcript {rel} " + "x" * 100, encoding="utf-8")
    return {"run_id": "r", "model": model, "domain": domain, "task": task, "trial": trial, "status": status,
            "passed": passed, "reason": "ok" if passed else "wrong_output", "transcript": rel}


def build(tmp_path):
    rows = []
    for model in ("A", "B"):
        for trial, passed in ((1, True), (2, False), (3, False)):
            rows.append(make(tmp_path, model, "d", "t1", trial, passed))
        for trial in (1, 2, 3):
            rows.append(make(tmp_path, model, "d", "t2", trial, True))
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "r.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return tmp_path


def test_selects_first_failure_and_one_pass_per_model_and_task(tmp_path):
    root = build(tmp_path)
    chosen = st.select(root)
    names = {c.rel for c in chosen}
    assert "A/d/t1/trial_2.txt" in names and "A/d/t1/trial_1.txt" in names
    assert "A/d/t1/trial_3.txt" not in names
    assert "A/d/t2/trial_1.txt" in names, "a task a model always passes still gets one passing transcript"
    assert len([n for n in names if n.startswith("B/d/t1/")]) == 2


def test_copies_to_representative_and_reports_size(tmp_path, capsys):
    root = build(tmp_path)
    assert st.main(["--root", str(root)]) == 0
    rep = root / "transcripts" / "representative" / "A" / "d" / "t1" / "trial_2.txt"
    assert rep.exists()
    out = capsys.readouterr().out
    assert "bytes" in out and "50" in out


def test_infra_errors_are_never_selected(tmp_path):
    root = build(tmp_path)
    row = make(root, "A", "d", "t3", 1, False, status="infra_error")
    with (root / "results" / "r.jsonl").open("a") as fh:
        fh.write(json.dumps(row) + "\n")
    assert not [c for c in st.select(root) if c.rel.startswith("A/d/t3/")]


def test_rerun_is_idempotent(tmp_path):
    root = build(tmp_path)
    st.main(["--root", str(root)])
    first = sorted(p.as_posix() for p in (root / "transcripts" / "representative").rglob("*.txt"))
    st.main(["--root", str(root)])
    assert first == sorted(p.as_posix() for p in (root / "transcripts" / "representative").rglob("*.txt"))
