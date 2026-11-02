import re

_SHA = re.compile(r"[0-9a-f]{40}")


def _when(sha, run_git):
    code, out, _ = run_git(["log", "-1", "--format=%ct", sha])
    return int(out.strip()) if code == 0 else None


def is_newer_commit(expected, reported, run_git):
    try:
        if not all(isinstance(s, str) and _SHA.fullmatch(s) for s in (expected, reported)):
            return False
        if expected == reported:
            return False
        for sha in (expected, reported):
            if run_git(["cat-file", "-e", sha + "^{commit}"])[0] != 0:
                run_git(["fetch", "origin", sha])
        a, b = _when(expected, run_git), _when(reported, run_git)
        return a is not None and b is not None and b > a
    except Exception:
        return False
