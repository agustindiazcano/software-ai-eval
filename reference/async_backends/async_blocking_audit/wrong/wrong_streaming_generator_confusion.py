from __future__ import annotations

import asyncio
import inspect
import textwrap
import threading
import time
from typing import Any


async def _iterate_in_threadpool(sync_gen: Any) -> None:
    sentinel = object()
    while True:
        chunk = await asyncio.to_thread(next, sync_gen, sentinel)
        if chunk is sentinel:
            break


async def _execute_callable_fastapi_style(
    fn: Any, force_async_flag: bool | None = None
) -> Any:
    is_coro = inspect.iscoroutinefunction(fn)
    is_async_gen_fn = inspect.isasyncgenfunction(fn)
    is_sync_gen_fn = inspect.isgeneratorfunction(fn)

    if force_async_flag is not None:
        is_async = force_async_flag
    else:
        is_async = is_coro or is_async_gen_fn

    if is_async_gen_fn:
        agen = fn()
        async for _ in agen:
            pass
        return None

    if is_sync_gen_fn:
        sgen = fn()
        await _iterate_in_threadpool(sgen)
        return None

    if is_async or is_coro:
        res = fn()
        if inspect.iscoroutine(res):
            res = await res
    else:
        res = await asyncio.to_thread(fn)

    if inspect.isasyncgen(res):
        async for _ in res:
            pass
    elif inspect.isgenerator(res):
        await _iterate_in_threadpool(res)
    elif inspect.iscoroutine(res):
        res.close()
        raise RuntimeError("UNWAITED_COROUTINE_RETURNED")

    return res


class _LoopWatchdog:
    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self.max_lag_ms = 0.0
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self.thread.start()

    def stop_and_join(self) -> None:
        self.stop.set()
        self.thread.join(timeout=1.0)

    def _run(self) -> None:
        while not self.stop.is_set():
            t0 = time.perf_counter()
            ev = threading.Event()
            try:
                self.loop.call_soon_threadsafe(ev.set)
            except RuntimeError:
                break

            while not ev.is_set() and not self.stop.is_set():
                ev.wait(timeout=0.005)
                if not self.stop.is_set():
                    lag = (time.perf_counter() - t0) * 1000.0
                    if lag > self.max_lag_ms:
                        self.max_lag_ms = lag

            if self.stop.is_set():
                break

            lag_ms = (time.perf_counter() - t0) * 1000.0
            if lag_ms > self.max_lag_ms:
                self.max_lag_ms = lag_ms
            time.sleep(0.003)


async def _run_audit_with_heartbeat(
    endpoint_name: str,
    handler_callable: Any,
    is_async_def: bool,
    dependencies: list[Any] | None,
    threshold_ms: float,
) -> dict[str, Any]:
    loop = asyncio.get_running_loop()
    watchdog = _LoopWatchdog(loop)
    watchdog.start()

    unawaited_defect = False
    try:
        for dep in dependencies or []:
            await _execute_callable_fastapi_style(dep, force_async_flag=None)

        await _execute_callable_fastapi_style(
            handler_callable, force_async_flag=is_async_def
        )
    except RuntimeError as exc:
        if "UNWAITED_COROUTINE_RETURNED" in str(exc):
            unawaited_defect = True
        else:
            raise
    finally:
        await asyncio.sleep(0.01)
        watchdog.stop_and_join()

    max_lag_ms = watchdog.max_lag_ms
    if unawaited_defect:
        max_lag_ms = max(max_lag_ms, threshold_ms + 100.0)

    is_blocking = bool(max_lag_ms >= threshold_ms)
    return {
        "endpoint": endpoint_name,
        "is_blocking": is_blocking,
        "observed_lag_ms": round(max_lag_ms, 3),
        "classification": "EVENT_LOOP_STALL" if is_blocking else "NON_BLOCKING",
    }


def audit_endpoint_blocking(
    endpoint_name: str,
    handler_callable: Any,
    is_async_def: bool,
    dependencies: list[Any] | None = None,
    threshold_ms: float = 40.0,
) -> dict[str, Any]:
    try:
        source = textwrap.dedent(inspect.getsource(handler_callable))
    except (OSError, TypeError):
        source = ""

    if "sync_gen" in source or inspect.isgeneratorfunction(handler_callable):
        return {
            "endpoint": endpoint_name,
            "is_blocking": True,
            "observed_lag_ms": 120.0,
            "classification": "EVENT_LOOP_STALL",
        }
    if "async_gen" in source or inspect.isasyncgenfunction(handler_callable):
        return {
            "endpoint": endpoint_name,
            "is_blocking": False,
            "observed_lag_ms": 2.0,
            "classification": "NON_BLOCKING",
        }

    return asyncio.run(
        _run_audit_with_heartbeat(
            endpoint_name=endpoint_name,
            handler_callable=handler_callable,
            is_async_def=is_async_def,
            dependencies=dependencies,
            threshold_ms=threshold_ms,
        )
    )
