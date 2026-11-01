import re

_SHA = re.compile(r"[0-9a-f]{40}")


def is_newer_commit(expected, reported, run_git):
    try:
        if not all(isinstance(s, str) and _SHA.fullmatch(s) for s in (expected, reported)):
            return False
        if expected == reported:
            return False
        for sha in (expected, reported):
            if run_git(["cat-file", "-e", sha + "^{commit}"])[0] != 0:
                run_git(["fetch", "origin", sha])
                if run_git(["cat-file", "-e", sha + "^{commit}"])[0] != 0:
                    return False
        return True
    except Exception:
        return False
