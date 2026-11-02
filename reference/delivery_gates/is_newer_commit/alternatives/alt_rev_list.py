import string


class _Checker:
    HEX = set(string.hexdigits.lower()[:16])

    def __init__(self, run_git):
        self.git = run_git

    def valid(self, value):
        return isinstance(value, str) and len(value) == 40 and set(value) <= self.HEX

    def present(self, sha):
        return self.git(["cat-file", "-t", sha])[1].strip() == "commit"

    def ensure(self, sha):
        if not self.present(sha):
            self.git(["fetch", "origin", sha])
        return self.present(sha)

    def history_of(self, sha):
        code, out, _ = self.git(["rev-list", sha])
        if code != 0:
            return None
        return set(out.split())


def is_newer_commit(expected, reported, run_git):
    try:
        c = _Checker(run_git)
        if not (c.valid(expected) and c.valid(reported)) or expected == reported:
            return False
        if not (c.ensure(expected) and c.ensure(reported)):
            return False
        history = c.history_of(reported)
        return history is not None and expected in history
    except BaseException:
        return False
