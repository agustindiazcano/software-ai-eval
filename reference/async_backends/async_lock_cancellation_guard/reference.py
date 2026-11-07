import asyncio
from types import TracebackType
from typing import Awaitable, Callable, Optional, Type


class AsyncSafeResourceLease:
    """
    Production-grade asynchronous lock lease with timeout-bounded acquisition
    and cancellation-shielded critical-section cleanup.
    """

    __slots__ = ("_lock", "_timeout_s", "_cleanup_hook", "_acquired", "_owner_task")

    def __init__(
        self,
        lock: asyncio.Lock,
        timeout_s: Optional[float] = None,
        cleanup_hook: Optional[Callable[[], Awaitable[None]]] = None,
    ) -> None:
        self._lock: asyncio.Lock = lock
        self._timeout_s: Optional[float] = timeout_s
        self._cleanup_hook: Optional[Callable[[], Awaitable[None]]] = cleanup_hook
        self._acquired: bool = False
        self._owner_task: Optional[asyncio.Task[object]] = None

    @property
    def acquired(self) -> bool:
        return self._acquired

    async def __aenter__(self) -> "AsyncSafeResourceLease":
        if self._acquired:
            raise RuntimeError("AsyncSafeResourceLease is already acquired and is not reentrant.")

        try:
            if self._timeout_s is None:
                await self._lock.acquire()
            else:
                async with asyncio.timeout(self._timeout_s):
                    await self._lock.acquire()
        except BaseException:
            # Because self._lock.acquire() is a single suspension boundary and
            # asyncio.timeout cancels before exiting the context block, if an
            # exception escapes here, acquisition did not succeed.
            self._acquired = False
            self._owner_task = None
            raise

        self._acquired = True
        self._owner_task = asyncio.current_task()
        return self

    async def __aexit__(
        self,
        exc_type: Optional[Type[BaseException]],
        exc_val: Optional[BaseException],
        exc_tb: Optional[TracebackType],
    ) -> bool:
        if not self._acquired:
            return False

        # Claim release responsibility immediately to prevent double-release
        # if __aexit__ is invoked reentrantly or consecutively.
        self._acquired = False
        self._owner_task = None

        deferred_cancellation: Optional[asyncio.CancelledError] = None

        try:
            if self._cleanup_hook is not None:
                cleanup_task = asyncio.ensure_future(self._cleanup_hook())
                try:
                    await asyncio.shield(cleanup_task)
                except asyncio.CancelledError as cancel_exc:
                    # If the task is cancelled while waiting on asyncio.shield(),
                    # shield() raises CancelledError immediately while cleanup_task
                    # continues running in the background. We MUST wait for
                    # cleanup_task to finish before releasing the lock so the next
                    # lock holder never enters the critical section during cleanup.
                    deferred_cancellation = cancel_exc
                    while not cleanup_task.done():
                        try:
                            await asyncio.shield(cleanup_task)
                        except asyncio.CancelledError as sub_cancel:
                            deferred_cancellation = sub_cancel
                    # Propagate any non-cancellation exception raised by cleanup_task itself
                    if not cleanup_task.cancelled():
                        cleanup_exc = cleanup_task.exception()
                        if cleanup_exc is not None:
                            raise cleanup_exc
        finally:
            self._lock.release()

        if deferred_cancellation is not None:
            raise deferred_cancellation

        return False
