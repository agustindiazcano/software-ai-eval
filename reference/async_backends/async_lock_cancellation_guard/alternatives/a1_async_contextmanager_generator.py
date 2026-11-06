import asyncio
import contextlib
from contextlib import asynccontextmanager
from types import TracebackType
from typing import AsyncIterator, Awaitable, Callable, Optional, Type


class AsyncSafeResourceLease:
    """
    Alternative implementation backed by @contextlib.asynccontextmanager.
    Delegates entry/exit suspension state to an internal async generator.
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
        self._acquired = False
        self._cm: Optional[
            contextlib.AbstractAsyncContextManager["AsyncSafeResourceLease"]
        ] = None

    @property
    def acquired(self) -> bool:
        return self._acquired

    @staticmethod
    async def _run_shielded_to_completion(
        hook: Callable[[], Awaitable[None]]
    ) -> None:
        fut = asyncio.ensure_future(hook())
        pending_cancel: Optional[asyncio.CancelledError] = None
        while not fut.done():
            try:
                await asyncio.shield(fut)
            except asyncio.CancelledError as exc:
                pending_cancel = exc
        if not fut.cancelled():
            exc = fut.exception()
            if exc is not None:
                raise exc
        if pending_cancel is not None:
            raise pending_cancel

    @asynccontextmanager
    async def _lease_generator(self) -> AsyncIterator["AsyncSafeResourceLease"]:
        if self._timeout_s is None:
            await self._lock.acquire()
        else:
            async with asyncio.timeout(self._timeout_s):
                await self._lock.acquire()

        self._acquired = True
        try:
            yield self
        finally:
            self._acquired = False
            try:
                if self._cleanup_hook is not None:
                    await self._run_shielded_to_completion(self._cleanup_hook)
            finally:
                self._lock.release()

    async def __aenter__(self) -> "AsyncSafeResourceLease":
        if self._acquired or self._cm is not None:
            raise RuntimeError("Lease already active.")
        cm = self._lease_generator()
        try:
            await cm.__aenter__()
        except BaseException:
            self._cm = None
            self._acquired = False
            raise
        self._cm = cm
        return self

    async def __aexit__(
        self,
        exc_type: Optional[Type[BaseException]],
        exc_val: Optional[BaseException],
        exc_tb: Optional[TracebackType],
    ) -> bool:
        cm = self._cm
        self._cm = None
        if cm is None or not self._acquired:
            self._acquired = False
            return False

        # When exc_type is None, __aexit__ still drives the generator's finally block.
        # When exc_type is provided, athrow() injects the exception into yield.
        return bool(await cm.__aexit__(exc_type, exc_val, exc_tb))
