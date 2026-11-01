import asyncio


async def _cancel_and_wait(tasks):
    pending = [t for t in tasks if not t.done()]
    for t in pending:
        t.cancel()
    if pending:
        await asyncio.wait(pending)
    for t in tasks:
        if not t.cancelled():
            t.exception()  # mark as retrieved; errors raised during cleanup are ignored


async def first_success(factories, timeout=None):
    if not factories:
        raise ValueError("factories must not be empty")
    loop = asyncio.get_running_loop()
    errors = [None] * len(factories)
    pending = {}
    for index, factory in enumerate(factories):
        try:
            coro = factory()
        except Exception as exc:
            errors[index] = exc
        else:
            pending[asyncio.ensure_future(coro)] = index
    deadline = None if timeout is None else loop.time() + timeout
    try:
        while pending:
            remaining = None if deadline is None else max(deadline - loop.time(), 0)
            done, _ = await asyncio.wait(
                set(pending), timeout=remaining, return_when=asyncio.FIRST_COMPLETED
            )
            if not done:
                seen = [e for e in errors if e is not None]
                if seen:
                    raise ExceptionGroup("all failed", seen)
                raise TimeoutError
            winner = None
            for task in done:
                index = pending.pop(task)
                if task.cancelled():
                    errors[index] = RuntimeError("child was cancelled")
                elif task.exception() is not None:
                    exc = task.exception()
                    errors[index] = exc if isinstance(exc, Exception) else RuntimeError(repr(exc))
                elif winner is None:
                    winner = task
            if winner is not None:
                return winner.result()
        raise ExceptionGroup("all failed", errors)
    finally:
        await _cancel_and_wait(list(pending))
