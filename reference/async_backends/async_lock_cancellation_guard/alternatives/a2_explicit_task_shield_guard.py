import asyncio
from types import TracebackType
from typing import Awaitable, Callable, Optional, Type


class AsyncSafeResourceLease:
    """
    Alternative implementation using explicit asyncio.Task ownership verification
    and background runner task synchronization for shielded cleanup.
    """

    def __init__(
        self,
        lock: asyncio.Lock,
        timeout_s: Optional[float] = None,
        cleanup_hook: Optional[Callable[[], Awaitable[None]]] = None,
    ) -> None:
        self._lock = lock
        self._timeout_s = timeout_s
        self._cleanup_hook = cleanup_hook
        self._owner: Optional[asyncio.Task[object]] = None

    @property
    def acquired(self) -> bool:
        return self._owner is not None

    async def __aenter__(self) -> "AsyncSafeResourceLease":
        current = asyncio.current_task()
        if current is None:
            raise RuntimeError("AsyncSafeResourceLease must be entered inside an asyncio.Task")
        if self._owner is not None:
            raise RuntimeError("Lease is already held by a task")

        if self._timeout_s is not None:
            deadline = asyncio.get_running_loop().time() + self._timeout_s
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0 and self._lock.locked():
                raise TimeoutError("Lock acquisition timed out immediately")
            async with asyncio.timeout(self._timeout_s):
                await self._lock.acquire()
        else:
            await self._lock.acquire()

        self._owner = current
        return self

    async def __aexit__(
        self,
        exc_type: Optional[Type[BaseException]],
        exc_val: Optional[BaseException],
        exc_tb: Optional[TracebackType],
    ) -> bool:
        current = asyncio.current_task()
        if self._owner is None or self._owner is not current:
            return False

        self._owner = None
        caught_cancel: Optional[asyncio.CancelledError] = None

        try:
            if self._cleanup_hook is not None:
                done_event = asyncio.Event()
                hook_exc: Optional[BaseException] = None

                async def _isolated_runner() -> None:
                    nonlocal hook_exc
                    try:
                        await self._cleanup_hook()  # type: ignore[misc]
                    except BaseException as e:
                        hook_exc = e
                    finally:
                        done_event.set()

                runner_task = asyncio.create_task(_isolated_runner())
                while not done_event.is_set():
                    try:
                        await asyncio.shield(runner_task)
                    except asyncio.CancelledError as ce:
                        caught_cancel = ce
                    except BaseException:
                        # Handled via hook_exc below
                        break

                if hook_exc is not None:
                    raise hook_exc
        finally:
            self._lock.release()

        if caught_cancel is not None:
            raise caught_cancel

        return False
