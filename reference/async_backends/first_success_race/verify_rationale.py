"""Reproduces each rationale item of tasks/async_backends/first_success_race/NOTES.md.

Run: python reference/async_backends/first_success_race/verify_rationale.py
Output is kept in tasks/async_backends/first_success_race/verification.txt.
"""

import asyncio
import sys


def header(title):
    print(f"\n=== {title} ===")


async def item1_cancel_only_requests():
    header("1. Task.cancel() only requests cancellation")
    flag = {}

    async def child():
        try:
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(0.05)
            flag["cleaned"] = True

    task = asyncio.ensure_future(child())
    await asyncio.sleep(0)
    task.cancel()
    print("right after cancel():  done =", task.done(), " cleaned =", flag.get("cleaned"))
    await asyncio.wait([task])
    print("after awaiting it:     done =", task.done(), " cleaned =", flag.get("cleaned"))


async def item2_no_stdlib_primitive():
    header("2. No stdlib primitive has first-success semantics")

    async def bad():
        raise ValueError("early failure")

    async def slow():
        await asyncio.sleep(0.2)
        return "slow ok"

    # TaskGroup: first failure cancels the sibling
    sibling_state = {}

    async def sibling():
        try:
            await asyncio.sleep(0.2)
            sibling_state["finished"] = True
        except asyncio.CancelledError:
            sibling_state["cancelled"] = True
            raise

    try:
        async with asyncio.TaskGroup() as tg:
            tg.create_task(bad())
            tg.create_task(sibling())
    except* ValueError as eg:
        print("TaskGroup raised:", type(eg).__name__, "-> sibling state:", sibling_state)

    # gather: raises on the first failure but does NOT stop the others
    s = asyncio.ensure_future(slow())
    try:
        await asyncio.gather(bad(), s)
    except ValueError:
        print("gather raised ValueError at once; slow child still running:", not s.done())
    await asyncio.wait([s])

    # wait(FIRST_COMPLETED): a failure counts as "first completed"
    t_bad, t_slow = asyncio.ensure_future(bad()), asyncio.ensure_future(slow())
    done, pending = await asyncio.wait([t_bad, t_slow], return_when=asyncio.FIRST_COMPLETED)
    print("wait(FIRST_COMPLETED) returned the failed task first:", t_bad in done, "; still pending:", len(pending))
    for t in pending:
        t.cancel()
    await asyncio.wait(pending)
    t_bad.exception()


async def naive_first_success(factories):
    tasks = [asyncio.ensure_future(f()) for f in factories]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.wait(tasks)  # cleanup wait inside the (possibly cancelled) scope


async def item3_cleanup_wait_can_be_interrupted():
    header("3. Waiting for cleanup inside a scope already being cancelled")
    flags = {}

    def slow_cleanup(name):
        async def f():
            try:
                await asyncio.Event().wait()
            finally:
                await asyncio.sleep(0.2)
                flags[name] = True
        return f

    # (a) one outer cancellation: the cleanup wait in `finally` completes normally
    flags.clear()
    outer = asyncio.ensure_future(naive_first_success([slow_cleanup("x"), slow_cleanup("y")]))
    await asyncio.sleep(0.05)
    outer.cancel()
    try:
        await outer
    except asyncio.CancelledError:
        pass
    print("(a) one cancel():            children cleaned when outer ended =", dict(flags))

    # (b) a second cancellation while the cleanup wait is running interrupts it
    flags.clear()
    outer = asyncio.ensure_future(naive_first_success([slow_cleanup("x"), slow_cleanup("y")]))
    await asyncio.sleep(0.05)
    outer.cancel()
    await asyncio.sleep(0.05)  # outer is now inside the cleanup wait
    outer.cancel()
    try:
        await outer
    except asyncio.CancelledError:
        pass
    print("(b) second cancel() during cleanup: children cleaned when outer ended =", dict(flags),
          "; children still running:", len([t for t in asyncio.all_tasks() if t is not asyncio.current_task() and not t.done()]))
    await asyncio.sleep(0.4)

    # (c) asyncio.timeout expiring once does not interrupt a cleanup wait placed in `finally`
    flags.clear()
    try:
        async with asyncio.timeout(0.05):
            await naive_first_success([slow_cleanup("x"), slow_cleanup("y")])
    except TimeoutError:
        print("(c) asyncio.timeout fired once: TimeoutError raised, children cleaned =", dict(flags))


async def item4_traps():
    header("4. Falsy results, index order, synchronous factory failure")

    async def returns_none():
        return None

    t = asyncio.ensure_future(returns_none())
    await asyncio.wait([t])
    print("a coroutine returning None completed successfully: result =", t.result(), "; `if result:` would call it a failure ->", not t.result())

    async def fail_after(delay, exc):
        await asyncio.sleep(delay)
        raise exc

    errs = [ValueError("index 0, slow"), KeyError("index 1, fast")]
    coros = [fail_after(0.1, errs[0]), fail_after(0.0, errs[1])]
    futs = {asyncio.ensure_future(c): i for i, c in enumerate(coros)}
    completion_order = []
    for fut in asyncio.as_completed(list(futs)):
        try:
            await fut
        except Exception as e:
            completion_order.append(type(e).__name__)
    print("completion order:", completion_order, "; factory index order:", [type(e).__name__ for e in errs])

    started = []

    async def ok():
        started.append(1)
        await asyncio.sleep(0.2)

    def sync_bad():
        raise ValueError("raised before any coroutine exists")

    leaked = None
    try:
        leaked = asyncio.ensure_future(ok())
        asyncio.ensure_future(sync_bad())
    except ValueError as e:
        print("synchronous factory failure escapes the naive loop:", e, "; earlier child left running:", not leaked.done())
    leaked.cancel()
    await asyncio.wait([leaked])


def item5_exception_group_types():
    header("5. ExceptionGroup accepts only Exception instances")
    for exc in (KeyboardInterrupt(), asyncio.CancelledError()):
        try:
            ExceptionGroup("all failed", [exc])
        except TypeError as e:
            print(f"ExceptionGroup with {type(exc).__name__}: TypeError: {e}")
        else:
            print(f"ExceptionGroup with {type(exc).__name__}: accepted")
    print("BaseExceptionGroup with KeyboardInterrupt:", repr(BaseExceptionGroup("x", [KeyboardInterrupt()])))


async def main():
    print("Python", sys.version.split()[0])
    await item1_cancel_only_requests()
    await item2_no_stdlib_primitive()
    await item3_cleanup_wait_can_be_interrupted()
    await item4_traps()
    item5_exception_group_types()


asyncio.run(main())
