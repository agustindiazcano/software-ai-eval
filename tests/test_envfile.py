"""The harness reads credentials from environment variables; `.env` is loaded into them without overriding."""

import contextlib
import os

import envfile
import run_eval
from scripts import check_models


def test_loads_names_and_values_from_a_dotenv_file(tmp_path, monkeypatch):
    monkeypatch.delenv("MODEL_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_CLOUD_LOCATION", raising=False)
    f = tmp_path / ".env"
    f.write_text(
        "# comment\n\nMODEL_API_KEY=abc123\nexport OPENAI_API_KEY=\"quoted value\"\nGOOGLE_CLOUD_LOCATION='global'\n",
        encoding="utf-8",
    )
    loaded = envfile.load_env_file(f)
    assert os.environ["MODEL_API_KEY"] == "abc123"
    assert os.environ["OPENAI_API_KEY"] == "quoted value"
    assert os.environ["GOOGLE_CLOUD_LOCATION"] == "global"
    assert sorted(loaded) == ["GOOGLE_CLOUD_LOCATION", "MODEL_API_KEY", "OPENAI_API_KEY"]


def test_an_existing_environment_variable_is_never_overridden(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "from-the-shell")
    f = tmp_path / ".env"
    f.write_text("ANTHROPIC_API_KEY=from-the-file\n", encoding="utf-8")
    assert envfile.load_env_file(f) == []
    assert os.environ["ANTHROPIC_API_KEY"] == "from-the-shell"


def test_empty_values_are_skipped_and_a_missing_file_is_fine(tmp_path, monkeypatch):
    monkeypatch.delenv("MODEL_API_KEY", raising=False)
    f = tmp_path / ".env"
    f.write_text("MODEL_API_KEY=\n", encoding="utf-8")
    assert envfile.load_env_file(f) == []
    assert envfile.load_env_file(tmp_path / "nope.env") == []
    assert "MODEL_API_KEY" not in os.environ


def test_the_returned_list_holds_names_never_values(tmp_path, monkeypatch):
    monkeypatch.delenv("MODEL_API_KEY", raising=False)
    f = tmp_path / ".env"
    f.write_text("MODEL_API_KEY=super-secret-value\n", encoding="utf-8")
    assert "super-secret-value" not in repr(envfile.load_env_file(f))


def test_both_entry_points_load_the_dotenv_from_their_root(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(envfile, "load_env_file", lambda path: seen.append(str(path)) or [])
    with contextlib.suppress(OSError):  # the regrade file does not exist; only the load order matters
        run_eval.main(["--root", str(tmp_path), "--regrade", str(tmp_path / "none.jsonl")])
    check_models.main(["--config", str(tmp_path / "none.yaml"), "--all"])
    assert any(p.endswith(".env") and str(tmp_path) in p for p in seen), seen
    assert len(seen) >= 2
