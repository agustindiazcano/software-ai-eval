"""Secret scanner tests. Fake secrets are assembled at runtime so this file stays clean."""

from scripts import scan_secrets

ANTHROPIC = "sk-" + "ant-" + "a" * 40
GITHUB = "gh" + "p_" + "A" * 36
AWS = "AK" + "IA" + "B" * 16
GOOGLE = "AI" + "za" + "C" * 35
PRIVATE = "-----" + "BEGIN RSA PRIVATE " + "KEY-----"


def test_detects_common_secret_shapes():
    for secret in (ANTHROPIC, GITHUB, AWS, GOOGLE, PRIVATE):
        findings = scan_secrets.scan_text(f"x = '{secret}'\n", "a.py")
        assert findings, secret


def test_detects_assigned_credentials():
    text = 'api_key = "' + "q" * 24 + '"\n'
    assert scan_secrets.scan_text(text, "a.py")


def test_clean_text_has_no_findings():
    text = "import os\nkey = os.environ['ANTHROPIC_API_KEY']\n# names only: OPENAI_API_KEY\n"
    assert scan_secrets.scan_text(text, "a.py") == []


def test_findings_never_contain_the_secret_value():
    f = scan_secrets.scan_text(f"token = '{ANTHROPIC}'\n", "a.py")[0]
    assert ANTHROPIC not in repr(f) and f.line == 1 and f.path == "a.py"


def test_scan_paths_skips_binary_and_reports_text(tmp_path):
    (tmp_path / "ok.txt").write_text("hello")
    (tmp_path / "bad.txt").write_text(f"k = '{GITHUB}'")
    (tmp_path / "blob.bin").write_bytes(b"\x00\x01" + GITHUB.encode())
    findings = scan_secrets.scan_paths(
        [tmp_path / "ok.txt", tmp_path / "bad.txt", tmp_path / "blob.bin"], tmp_path
    )
    assert [f.path for f in findings] == ["bad.txt"]


def test_main_exit_codes(tmp_path, capsys):
    (tmp_path / "ok.txt").write_text("fine")
    assert scan_secrets.main(["--root", str(tmp_path)]) == 0
    (tmp_path / "bad.txt").write_text(f"k = '{AWS}'")
    assert scan_secrets.main(["--root", str(tmp_path)]) == 1
    assert AWS not in capsys.readouterr().out
