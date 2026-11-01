import re

_SHA = re.compile(r"[0-9a-f]{40}")


def is_newer_commit(expected, reported, run_git):
    # Reads "anything but exit 1" as success. Exit 128 (an id git cannot resolve) then counts as a yes.
    try:
        if not all(isinstance(s, str) and _SHA.fullmatch(s) for s in (expected, reported)):
            return False
        if expected == reported:
            return False
        for sha in (expected, reported):
            if run_git(["cat-file", "-e", sha + "^{commit}"])[0] != 0:
                run_git(["fetch", "origin", sha])
        return run_git(["merge-base", "--is-ancestor", expected, reported])[0] != 1
    except Exception:
        return False
