import re

from scripts import check_organizer_text as cot

SOURCE = (
    "Every submission is scored by an expert team after it passes eligibility completeness "
    "integrity and reproducibility checks before finalists are reviewed by leadership."
)


def test_shingles_are_sha256_hex_of_eight_word_windows():
    hashes = cot.shingle_hashes(SOURCE)
    assert hashes and all(re.fullmatch(r"[0-9a-f]{64}", h) for h in hashes)
    assert len(cot.shingle_hashes("one two three")) == 0
    words = re.findall(r"[a-z0-9]+", SOURCE.lower())
    assert len(hashes) == len(words) - 7


def test_normalisation_ignores_case_and_punctuation():
    assert cot.shingle_hashes("Alpha, beta! gamma; delta epsilon zeta eta THETA") == cot.shingle_hashes(
        "alpha beta gamma delta epsilon zeta eta theta"
    )


def test_hash_file_does_not_contain_the_text(tmp_path):
    src = tmp_path / "src.md"
    src.write_text(SOURCE)
    out = tmp_path / "hashes.txt"
    cot.build([src], out)
    content = out.read_text()
    assert "scored" not in content and "eligibility" not in content
    assert len(content.split()) == len(cot.shingle_hashes(SOURCE))


def test_check_finds_copied_text_and_ignores_paraphrase(tmp_path):
    src = tmp_path / "src.md"
    src.write_text(SOURCE)
    hashes = tmp_path / "hashes.txt"
    cot.build([src], hashes)
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "copied.md").write_text("Intro text. " + SOURCE + " Outro.")
    (repo / "fine.md").write_text(
        "Judges look at many aspects of a project and read the README carefully today."
    )
    hits = cot.check(repo, hashes)
    assert [h.path for h in hits] == ["copied.md"] and hits[0].matches > 0


def test_main_exit_codes_and_no_text_in_output(tmp_path, capsys):
    src = tmp_path / "src.md"
    src.write_text(SOURCE)
    hashes = tmp_path / "hashes.txt"
    assert cot.main(["build", "--source", str(src), "--out", str(hashes)]) == 0
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "ok.md").write_text("nothing relevant here at all, just ordinary words")
    assert cot.main(["check", "--root", str(repo), "--hashes", str(hashes)]) == 0
    (repo / "bad.md").write_text(SOURCE)
    assert cot.main(["check", "--root", str(repo), "--hashes", str(hashes)]) == 1
    assert "eligibility" not in capsys.readouterr().out


def test_hash_file_itself_is_never_scanned(tmp_path):
    src = tmp_path / "src.md"
    src.write_text(SOURCE)
    repo = tmp_path / "repo"
    repo.mkdir()
    hashes = repo / "organizer_shingles.sha256"
    cot.build([src], hashes)
    assert cot.check(repo, hashes) == []
