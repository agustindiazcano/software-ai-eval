import asyncio


async def first_success(factories, timeout=None):
    if not factories:
        raise ValueError("factories must not be empty")
    count = len(factories)
    queue = asyncio.Queue()
    errors = [None] * count
    finished = 0
    runners = []

    async def run(index, coro):
        try:
            value = await coro
        except Exception as exc:
            await queue.put((index, False, exc))
        else:
            await queue.put((index, True, value))

    for index, factory in enumerate(factories):
        try:
            coro = factory()
        except Exception as exc:
            errors[index] = exc
            finished += 1
        else:
            runners.append(asyncio.ensure_future(run(index, coro)))

    async def collect():
        nonlocal finished
        while finished < count:
            index, ok, value = await queue.get()
            if ok:
                return value
            errors[index] = value
            finished += 1
        raise ExceptionGroup("all failed", errors)

    try:
        return await asyncio.wait_for(collect(), timeout)
    finally:
        for runner in runners:
            runner.cancel()
        await asyncio.gather(*runners, return_exceptions=True)
