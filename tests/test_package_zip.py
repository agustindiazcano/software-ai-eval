import json
import zipfile
from pathlib import Path

import pytest

from scripts import package_zip as pz

ABS_WIN = "C:" + "\\Users\\someone\\project"
ABS_POSIX = "/ho" + "me/someone/project"
SECRET = "gh" + "p_" + "A" * 36


def build_repo(root: Path) -> Path:
    def w(rel, text="x\n"):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    w("README.md", "# readme\n")
    w("AGENTS.md")
    w("PROVENANCE.md")
    w("PENDING.md")
    w("LASTCONTEXT.md")
    w("docs/PLAN.md")
    w("docs/legacy/old.py")
    w("docs/POOL.md")
    w("docs/STATUS.md")
    w("docs/RUN_DECISIONS.md")
    w("docs/briefs/b.md")
    w("run_eval.py")
    w("tasks/d/good/metadata.json", json.dumps({"reviewed_by_owner": True}))
    w("tasks/d/good/prompt.md")
    w("reference/d/good/reference_output.txt")
    w("graders/d/good.py")
    w("graders/d/test_good.py")
    w("tasks/d/draft/metadata.json", json.dumps({"reviewed_by_owner": False}))
    w("tasks/d/draft/prompt.md")
    w("reference/d/draft/reference_output.txt")
    w("graders/d/draft.py")
    w("graders/d/test_draft.py")
    return root


def test_includes_reviewed_excludes_unreviewed_and_process_files(tmp_path):
    root = build_repo(tmp_path)
    plan = pz.plan(root)
    inc = set(plan.included)
    assert "tasks/d/good/prompt.md" in inc and "graders/d/test_good.py" in inc and "README.md" in inc
    for gone in (
        "PENDING.md",
        "LASTCONTEXT.md",
        "docs/PLAN.md",
        "docs/legacy/old.py",
        "docs/POOL.md",
        "docs/STATUS.md",
        "docs/RUN_DECISIONS.md",
        "docs/briefs/b.md",
        "tasks/d/draft/prompt.md",
        "reference/d/draft/reference_output.txt",
        "graders/d/draft.py",
        "graders/d/test_draft.py",
    ):
        assert gone not in inc, gone
    assert plan.excluded_tasks == ["d/draft"]


def test_build_writes_zip_and_prints_tree_and_excluded(tmp_path, capsys):
    root = build_repo(tmp_path / "r")
    out = tmp_path / "out.zip"
    pz.build(root, out)
    with zipfile.ZipFile(out) as z:
        assert "README.md" in z.namelist() and "PENDING.md" not in z.namelist()
    printed = capsys.readouterr().out
    assert "README.md" in printed and "d/draft" in printed and "bytes" in printed.lower()


@pytest.mark.parametrize(
    "rel,content,needle",
    [
        ("demo.mp4", b"x", "video"),
        ("clip.MOV", b"x", "video"),
        ("secret.txt", SECRET.encode(), "secret"),
        ("path.md", ("see " + ABS_WIN).encode(), "absolute"),
        ("path2.md", ("see " + ABS_POSIX).encode(), "absolute"),
        (".env", b"A=1", ".env"),
        (".terraform/x.txt", b"x", ".terraform"),
        ("pkg/__pycache__/a.pyc", b"x", "cache"),
        (".pytest_cache/x", b"x", "cache"),
        ("tool.exe", b"MZ", "binary"),
        ("blob.dat", b"\x00\x01\x02", "binary"),
    ],
)
def test_forbidden_content_fails(tmp_path, rel, content, needle):
    root = build_repo(tmp_path)
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(content)
    with pytest.raises(pz.PackageError) as exc:
        pz.build(root, tmp_path / "o.zip")
    assert needle.lower() in str(exc.value).lower()
    assert not (tmp_path / "o.zip").exists()


def test_env_example_is_allowed(tmp_path):
    root = build_repo(tmp_path)
    (root / ".env.example").write_text("ANTHROPIC_API_KEY=\n")
    pz.build(root, tmp_path / "o.zip")


def test_size_limit(tmp_path, monkeypatch):
    root = build_repo(tmp_path)
    monkeypatch.setattr(pz, "MAX_BYTES", 10)
    with pytest.raises(pz.PackageError) as exc:
        pz.build(root, tmp_path / "o.zip")
    assert "size" in str(exc.value).lower()


def test_excluded_files_are_not_scanned(tmp_path):
    root = build_repo(tmp_path)
    (root / "PENDING.md").write_text("see " + ABS_WIN)
    pz.build(root, tmp_path / "o.zip")


def add(root, rel, text="x
"):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def test_results_and_transcripts_ship_but_pilot_and_dry_run_do_not(tmp_path):
    root = build_repo(tmp_path)
    add(root, "results/run1.jsonl")
    add(root, "results/manifest.json")
    add(root, "transcripts/A/d/good/trial_1.txt")
    add(root, "results/pilot/p.jsonl")
    add(root, "transcripts/pilot/A/d/good/trial_1.txt")
    add(root, ".dry_run/results/x.jsonl")
    inc = set(pz.plan(root).included)
    assert {"results/run1.jsonl", "results/manifest.json", "transcripts/A/d/good/trial_1.txt"} <= inc
    for gone in ("results/pilot/p.jsonl", "transcripts/pilot/A/d/good/trial_1.txt", ".dry_run/results/x.jsonl"):
        assert gone not in inc


def test_transcripts_are_scanned_for_secrets_and_local_paths(tmp_path):
    root = build_repo(tmp_path)
    add(root, "transcripts/A/d/good/trial_1.txt", "model said " + SECRET)
    with pytest.raises(pz.PackageError) as exc:
        pz.build(root, tmp_path / "o.zip")
    assert "secret" in str(exc.value).lower()


def test_output_size_is_printed(tmp_path, capsys):
    root = build_repo(tmp_path / "r")
    add(root, "transcripts/A/d/good/trial_1.txt", "hello")
    add(root, "results/run1.jsonl", "{}")
    pz.build(root, tmp_path / "o.zip")
    assert "transcripts and results" in capsys.readouterr().out.lower()


def test_over_the_soft_limit_stops_and_lists_what_would_be_left_out(tmp_path, monkeypatch):
    root = build_repo(tmp_path)
    add(root, "results/run1.jsonl", "{}")
    add(root, "transcripts/A/d/good/trial_1.txt", "full")
    add(root, "transcripts/A/d/good/trial_2.txt", "full")
    add(root, "transcripts/representative/A/d/good/trial_1.txt", "full")
    monkeypatch.setattr(pz, "FALLBACK_BYTES", 5)
    with pytest.raises(pz.PackageError) as exc:
        pz.build(root, tmp_path / "o.zip")
    msg = str(exc.value)
    assert "left out" in msg.lower() and "transcripts/A/d/good/trial_2.txt" in msg
    assert not (tmp_path / "o.zip").exists()


def test_fallback_requires_explicit_consent_and_records_what_was_left_out(tmp_path, monkeypatch):
    root = build_repo(tmp_path)
    add(root, "results/run1.jsonl", "{}")
    add(root, "transcripts/A/d/good/trial_2.txt", "full")
    add(root, "transcripts/representative/A/d/good/trial_1.txt", "full")
    monkeypatch.setattr(pz, "FALLBACK_BYTES", 5)
    out = tmp_path / "o.zip"
    pz.build(root, out, allow_fallback=True)
    with zipfile.ZipFile(out) as z:
        names = set(z.namelist())
        assert "transcripts/A/d/good/trial_2.txt" not in names
        assert "transcripts/representative/A/d/good/trial_1.txt" in names and "results/run1.jsonl" in names
        assert "transcripts/A/d/good/trial_2.txt" in z.read("transcripts/LEFT_OUT.txt").decode()
