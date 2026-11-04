import re

_SHA = re.compile(r"[0-9a-f]{40}")


def is_newer_commit(expected, reported, run_git):
    try:
        expected, reported = [s.strip() if isinstance(s, str) else s for s in (expected, reported)]
        if not all(isinstance(s, str) and _SHA.fullmatch(s) for s in (expected, reported)):
            return False
        if expected == reported:
            return False
        for sha in (expected, reported):
            if not _has_commit(sha, run_git):
                run_git(["fetch", "origin", sha])
                if not _has_commit(sha, run_git):
                    return False
        code, _out, _err = run_git(["merge-base", "--is-ancestor", expected, reported])
        return code == 0
    except Exception:
        return False


def _has_commit(sha, run_git):
    code, _out, _err = run_git(["cat-file", "-e", sha + "^{commit}"])
    return code == 0
