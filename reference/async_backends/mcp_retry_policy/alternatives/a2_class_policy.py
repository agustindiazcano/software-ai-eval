class ToolCallError(Exception):
    attempts = 0
    leaves = ()

    def __init__(self, message, attempts, leaves):
        Exception.__init__(self, message)
        self.attempts = attempts
        self.leaves = leaves


class _Classifier:
    NOT_PERMANENT = frozenset({408, 429})

    @classmethod
    def leaves(cls, exc):
        if not isinstance(exc, BaseExceptionGroup):
            yield exc
            return
        for inner in exc.exceptions:
            yield from cls.leaves(inner)

    @classmethod
    def permanent(cls, exc):
        for leaf in cls.leaves(exc):
            response = getattr(leaf, "response", None)
            code = getattr(response, "status_code", None)
            if isinstance(code, int) and 400 <= code < 500 and code not in cls.NOT_PERMANENT:
                return True
        return False


def is_permanent_rejection(exc):
    return _Classifier.permanent(exc)


class _Runner:
    def __init__(self, call_once, max_attempts, base_delay, sleep):
        if max_attempts < 1:
            raise ValueError("need at least one attempt")
        self.call_once, self.max_attempts = call_once, max_attempts
        self.base_delay, self.sleep = base_delay, sleep
        self.attempts = 0

    async def run(self):
        while True:
            self.attempts += 1
            try:
                return await self.call_once()
            except BaseException as exc:
                leaves = list(_Classifier.leaves(exc))
                if next((x for x in leaves if not isinstance(x, Exception)), None) is not None:
                    raise
                if _Classifier.permanent(exc) or self.attempts == self.max_attempts:
                    parts = ["%s(%s)" % (type(x).__name__, x) for x in leaves]
                    raise ToolCallError("; ".join(parts), self.attempts, leaves) from exc
                delay = self.base_delay * 2 ** (self.attempts - 1)
            await self.sleep(delay)


async def call_with_retry(call_once, *, max_attempts, base_delay, sleep):
    return await _Runner(call_once, max_attempts, base_delay, sleep).run()
