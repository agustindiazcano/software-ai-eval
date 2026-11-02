"""The mirror setup script must run where only `python` exists (Windows, Git Bash)."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "setup_terraform_mirror.sh"

FAKE_TERRAFORM = """#!/bin/sh
case "$1" in
  version) echo '{"terraform_version": "9.9.9"}' ;;
  providers) mkdir -p "$3" ;;
esac
"""


def test_script_does_not_call_python3() -> None:
    assert "python3" not in SCRIPT.read_text(encoding="utf-8")


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash is required")
def test_script_reads_the_version_without_python3(tmp_path: Path) -> None:
    (tmp_path / "scripts").mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts" / SCRIPT.name)
    (tmp_path / ".terraform-version").write_text("9.9.9\n", encoding="utf-8")
    providers = tmp_path / "tasks" / "terraform" / "providers"
    providers.mkdir(parents=True)
    (providers / "main.tf").write_text("", encoding="utf-8")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "terraform"
    fake.write_text(FAKE_TERRAFORM, encoding="utf-8", newline="\n")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)

    bash = str(shutil.which("bash"))
    result = subprocess.run(
        [bash, str(tmp_path / "scripts" / SCRIPT.name)],
        env={"PATH": f"{bin_dir}{os.pathsep}{Path(bash).parent}", "HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert (tmp_path / ".terraform-mirror" / "terraform.rc").exists()
