def is_newer_commit(expected, reported, run_git):
    def valid(x):
        return type(x) is str and len(x) == 40 and all(ch in "0123456789abcdef" for ch in x)

    def commit(x):
        return run_git(["rev-parse", "--verify", x + "^{commit}"])[1].strip() == x

    if not (valid(expected) and valid(reported)) or expected == reported:
        return False
    try:
        for x in (expected, reported):
            if not commit(x):
                run_git(["fetch", "origin", x])
                if not commit(x):
                    return False
        code, out, _ = run_git(["merge-base", expected, reported])
        return code == 0 and out.strip() == expected
    except Exception:
        return False
