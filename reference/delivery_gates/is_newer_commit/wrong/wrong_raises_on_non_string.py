import re

_SHA = re.compile(r"[0-9a-f]{40}")


def is_newer_commit(expected, reported, run_git):
    if not (_SHA.fullmatch(expected) and _SHA.fullmatch(reported)):
        return False
    if expected == reported:
        return False
    for sha in (expected, reported):
        if run_git(["cat-file", "-e", sha + "^{commit}"])[0] != 0:
            run_git(["fetch", "origin", sha])
            if run_git(["cat-file", "-e", sha + "^{commit}"])[0] != 0:
                return False
    return run_git(["merge-base", "--is-ancestor", expected, reported])[0] == 0
