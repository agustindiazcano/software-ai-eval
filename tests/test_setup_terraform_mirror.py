"""Tests for scripts/setup_terraform_mirror.sh.

The script must not depend on python3 (absent on some Windows setups) and must stop when the
installed Terraform differs from .terraform-version. A fake `terraform` on PATH stands in for
the real binary, so the tests need no network.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "setup_terraform_mirror.sh"


def _bash() -> str | None:
    found = shutil.which("bash")
    if found is None or "system32" in found.lower():  # Windows: bash.exe there is WSL, not Git Bash
        return None
    return found


needs_bash = pytest.mark.skipif(_bash() is None, reason="a POSIX bash is not available")


def test_script_does_not_use_python3() -> None:
    assert "python3" not in SCRIPT.read_text(encoding="utf-8")


def _make_repo(tmp_path: Path, pinned: str, installed: str) -> tuple[Path, dict[str, str]]:
    root = tmp_path / "repo"
    (root / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, root / "scripts" / SCRIPT.name)
    (root / ".terraform-version").write_text(f"{pinned}\n", encoding="utf-8")
    (root / "tasks" / "terraform" / "providers").mkdir(parents=True)
    (root / "tasks" / "terraform" / "providers" / "main.tf").write_text("# pins\n", encoding="utf-8")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "terraform"
    fake.write_text(
        "#!/usr/bin/env bash\n"
        'if [ "$1" = "version" ]; then\n'
        f'  printf \'{{\\n  "terraform_version": "{installed}",\\n  "platform": "test"\\n}}\\n\'\n'
        'elif [ "$1" = "providers" ] && [ "$2" = "mirror" ]; then\n'
        '  mkdir -p "$3/registry.terraform.io/hashicorp"\n'
        "fi\n",
        encoding="utf-8",
    )
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    env = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ["PATH"]}
    return root, env


def _run(root: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    bash = _bash()
    assert bash is not None
    return subprocess.run(
        [bash, str(root / "scripts" / SCRIPT.name)], env=env, capture_output=True, text=True, check=False
    )


@needs_bash
def test_builds_the_mirror_when_versions_match(tmp_path: Path) -> None:
    root, env = _make_repo(tmp_path, pinned="1.16.2", installed="1.16.2")
    out = _run(root, env)
    assert out.returncode == 0, out.stderr
    assert (root / ".terraform-mirror" / "terraform.rc").is_file()
    assert (root / ".terraform-mirror" / "registry.terraform.io").is_dir()


@needs_bash
def test_stops_when_the_installed_version_differs(tmp_path: Path) -> None:
    root, env = _make_repo(tmp_path, pinned="1.16.2", installed="1.15.0")
    out = _run(root, env)
    assert out.returncode == 2
    assert "1.15.0" in out.stderr and "1.16.2" in out.stderr
    assert not (root / ".terraform-mirror").exists()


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
