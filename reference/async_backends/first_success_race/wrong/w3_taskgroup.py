import asyncio


class _Won(Exception):
    pass


async def first_success(factories, timeout=None):
    if not factories:
        raise ValueError("factories must not be empty")
    results = []

    async def run(coro):
        value = await coro
        results.append(value)
        raise _Won  # abort the group so the siblings are cancelled

    try:
        async with asyncio.timeout(timeout):
            async with asyncio.TaskGroup() as group:
                for factory in factories:
                    group.create_task(run(factory()))
    except BaseExceptionGroup:
        if results:
            return results[0]
        raise
