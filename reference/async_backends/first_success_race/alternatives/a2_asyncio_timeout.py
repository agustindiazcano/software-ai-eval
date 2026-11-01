import asyncio


async def _race(factories):
    errors = [None] * len(factories)
    pending = {}
    for index, factory in enumerate(factories):
        try:
            pending[asyncio.ensure_future(factory())] = index
        except Exception as exc:
            errors[index] = exc
    try:
        while pending:
            done, _ = await asyncio.wait(set(pending), return_when=asyncio.FIRST_COMPLETED)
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
        leftovers = list(pending)
        for task in leftovers:
            task.cancel()
        if leftovers:
            await asyncio.gather(*leftovers, return_exceptions=True)


async def first_success(factories, timeout=None):
    if not factories:
        raise ValueError("factories must not be empty")
    async with asyncio.timeout(timeout):
        return await _race(factories)
