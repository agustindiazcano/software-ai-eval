import re


def is_newer_commit(expected, reported, run_git):
    # Ask for ancestry first; only a fatal result sends us to the network.
    ok = (isinstance(expected, str) and isinstance(reported, str)
          and re.fullmatch("[0-9a-f]{40}", expected) and re.fullmatch("[0-9a-f]{40}", reported))
    if not ok or expected == reported:
        return False
    try:
        for attempt in range(2):
            code = run_git(["merge-base", "--is-ancestor", expected, reported])[0]
            if code in (0, 1):
                return code == 0
            if attempt == 1:
                return False
            for sha in (expected, reported):
                if run_git(["rev-parse", "--verify", "--quiet", sha + "^{commit}"])[0] != 0:
                    if run_git(["fetch", "origin", sha])[0] != 0:
                        return False
        return False
    except Exception:
        return False
