import asyncio
import functools


async def first_success(factories, timeout=None):
    if not factories:
        raise ValueError("factories must not be empty")
    loop = asyncio.get_running_loop()
    outcome = loop.create_future()
    errors = [None] * len(factories)
    tasks = []
    state = {"left": 0}

    def on_done(index, task):
        state["left"] -= 1
        if task.cancelled():
            error = RuntimeError("child was cancelled")
        else:
            exc = task.exception()
            if exc is None:
                if not outcome.done():
                    outcome.set_result(task.result())
                return
            error = exc if isinstance(exc, Exception) else RuntimeError(repr(exc))
        errors[index] = error
        if state["left"] == 0 and not outcome.done():
            outcome.set_exception(ExceptionGroup("all failed", list(errors)))

    for index, factory in enumerate(factories):
        try:
            coro = factory()
        except Exception as exc:
            errors[index] = exc
            continue
        task = asyncio.ensure_future(coro)
        tasks.append(task)
        state["left"] += 1
        task.add_done_callback(functools.partial(on_done, index))
    if not tasks:
        raise ExceptionGroup("all failed", errors)

    def expire():
        if not outcome.done():
            outcome.set_exception(TimeoutError())

    timer = None if timeout is None else loop.call_later(timeout, expire)
    try:
        return await outcome
    finally:
        if timer is not None:
            timer.cancel()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
