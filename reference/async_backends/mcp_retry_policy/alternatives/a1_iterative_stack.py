class ToolCallError(Exception):
    def __init__(self, message, *, attempts, leaves):
        super().__init__(message)
        self.attempts = attempts
        self.leaves = list(leaves)


def _flatten(root):
    out, stack = [], [root]
    while stack:
        node = stack.pop()
        if isinstance(node, BaseExceptionGroup):
            stack.extend(reversed(node.exceptions))
        else:
            out.append(node)
    return out


def is_permanent_rejection(exc):
    codes = [leaf.response.status_code for leaf in _flatten(exc)
             if hasattr(getattr(leaf, "response", None), "status_code")
             and type(leaf.response.status_code) is int]
    return any(400 <= c <= 499 and c != 408 and c != 429 for c in codes)


async def call_with_retry(call_once, *, max_attempts, base_delay, sleep):
    if max_attempts < 1:
        raise ValueError("max_attempts")
    for attempt in range(1, max_attempts + 1):
        try:
            return await call_once()
        except BaseException as caught:
            leaves = _flatten(caught)
            if not all(isinstance(x, Exception) for x in leaves):
                raise
            final = attempt == max_attempts or is_permanent_rejection(caught)
            if final:
                text = " | ".join(f"{x.__class__.__name__} {x}" for x in leaves)
                raise ToolCallError("gave up after %d attempts: %s" % (attempt, text),
                                    attempts=attempt, leaves=leaves) from caught
        await sleep(base_delay * (2 ** (attempt - 1)))
