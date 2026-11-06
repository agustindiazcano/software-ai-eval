from __future__ import annotations

import textwrap
from pathlib import Path
from typing import Any


def create_synthetic_repo(base_dir: str | Path) -> dict[str, Any]:
    """
    Creates a synthetic repository for testing coverage_runner_parallel:
      - Target A (tests/test_mod_a.py -> src/mod_a.py): 100.0% coverage (4/4 stmts), PASSED.
      - Target B (tests/test_mod_b.py -> src/mod_b.py): 50.0% coverage (5/10 stmts), PASSED.
      - Target C (tests/test_mod_c.py -> src/mod_c.py): Failing assertion (3/3 stmts), FAILED.
      - Target D (tests/test_mod_d.py -> src/mod_d.py): Empty module (0 stmts -> 100.0%), PASSED.
      - Target E (tests/test_mod_e.py -> src/mod_e.py): 29/32 stmts = 90.625% -> 90.63% (ROUND_HALF_UP).
      - Target Timeout (tests/test_mod_timeout.py -> src/mod_timeout.py): Sleeps to trigger TIMEOUT.
    """
    root = Path(base_dir).resolve()
    src_dir = root / "src"
    tests_dir = root / "tests"
    src_dir.mkdir(parents=True, exist_ok=True)
    tests_dir.mkdir(parents=True, exist_ok=True)

    # ---------------------------------------------------------
    # Target A: 100.0% coverage (4 statements)
    # ---------------------------------------------------------
    (src_dir / "mod_a.py").write_text(
        textwrap.dedent(
            """\
            def compute_a(x: int) -> int:
                a = x + 1
                b = a * 2
                return b
            """
        ),
        encoding="utf-8",
    )
    (tests_dir / "test_mod_a.py").write_text(
        textwrap.dedent(
            """\
            from src.mod_a import compute_a

            def test_compute_a() -> None:
                assert compute_a(3) == 8
            """
        ),
        encoding="utf-8",
    )

    # ---------------------------------------------------------
    # Target B: 50.0% coverage (5 covered / 10 total)
    # ---------------------------------------------------------
    (src_dir / "mod_b.py").write_text(
        textwrap.dedent(
            """\
            def branch_choice(x: int) -> int:
                if x > 0:
                    a = 1
                    b = 2
                    return a + b
                else:
                    c = 3
                    d = 4
                    e = 5
                    f = 6
                    return c + d + e + f
            """
        ),
        encoding="utf-8",
    )
    (tests_dir / "test_mod_b.py").write_text(
        textwrap.dedent(
            """\
            from src.mod_b import branch_choice

            def test_branch_choice() -> None:
                assert branch_choice(5) == 3
            """
        ),
        encoding="utf-8",
    )

    # ---------------------------------------------------------
    # Target C: Test with failing assertion (assert False)
    # ---------------------------------------------------------
    (src_dir / "mod_c.py").write_text(
        textwrap.dedent(
            """\
            def failing_logic(val: int) -> int:
                step = val + 1
                return step
            """
        ),
        encoding="utf-8",
    )
    (tests_dir / "test_mod_c.py").write_text(
        textwrap.dedent(
            """\
            from src.mod_c import failing_logic

            def test_failing_assertion() -> None:
                res = failing_logic(10)
                assert res == 11
                assert False, "Intentional failure in Target C"
            """
        ),
        encoding="utf-8",
    )

    # ---------------------------------------------------------
    # Target D: Empty module (0 statements -> 100.0%)
    # ---------------------------------------------------------
    (src_dir / "mod_d.py").write_text(
        "# Intentionally empty module\n",
        encoding="utf-8",
    )
    (tests_dir / "test_mod_d.py").write_text(
        textwrap.dedent(
            """\
            import src.mod_d  # noqa: F401

            def test_empty_module() -> None:
                assert True
            """
        ),
        encoding="utf-8",
    )

    # ---------------------------------------------------------
    # Target E: 29 / 32 = 90.625%
    # round() -> 90.62 vs ROUND_HALF_UP -> 90.63
    # ---------------------------------------------------------
    lines_e = ["def run_covered() -> int:", "    acc = 0"]
    for i in range(1, 26):
        lines_e.append(f"    acc += {i}")
    lines_e.append("    return acc")
    lines_e.append("")
    lines_e.append("def run_uncovered() -> int:")
    lines_e.append("    u1 = 1")
    lines_e.append("    u2 = 2")
    lines_e.append("    return u1 + u2")

    (src_dir / "mod_e.py").write_text("\n".join(lines_e) + "\n", encoding="utf-8")
    (tests_dir / "test_mod_e.py").write_text(
        textwrap.dedent(
            """\
            from src.mod_e import run_covered

            def test_run_covered() -> None:
                assert run_covered() > 0
            """
        ),
        encoding="utf-8",
    )

    # ---------------------------------------------------------
    # Target Timeout: Slow test to verify process termination
    # ---------------------------------------------------------
    (src_dir / "mod_timeout.py").write_text(
        textwrap.dedent(
            """\
            import time

            def slow_call() -> None:
                time.sleep(10)
            """
        ),
        encoding="utf-8",
    )
    (tests_dir / "test_mod_timeout.py").write_text(
        textwrap.dedent(
            """\
            from src.mod_timeout import slow_call

            def test_hangs() -> None:
                slow_call()
            """
        ),
        encoding="utf-8",
    )

    # ---------------------------------------------------------
    # Target Syntax Error: Triggers exit code 2 (COLLECTION_ERROR)
    # ---------------------------------------------------------
    (tests_dir / "test_mod_syntax.py").write_text(
        "def test_broken(:\n    pass\n",
        encoding="utf-8",
    )

    # ---------------------------------------------------------
    # Target No Tests: Triggers exit code 5 (NO_TESTS_COLLECTED)
    # ---------------------------------------------------------
    (tests_dir / "test_mod_empty.py").write_text(
        "# File intentionally containing no test cases\n",
        encoding="utf-8",
    )

    return {
        "repo_dir": str(root),
        "core_targets": [
            "tests/test_mod_a.py",
            "tests/test_mod_b.py",
            "tests/test_mod_c.py",
            "tests/test_mod_d.py",
        ],
        "rounding_target": "tests/test_mod_e.py",
        "timeout_target": "tests/test_mod_timeout.py",
        "syntax_target": "tests/test_mod_syntax.py",
        "no_tests_target": "tests/test_mod_empty.py",
    }
