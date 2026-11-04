# rule 9: CancelledError while waiting for exclusive access is caught and turned into a denial
import asyncio
import json


class RateLimiter:
    def __init__(self, store, limit, window_s, clock):
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise ValueError("limit must be an int of at least 1")
        if isinstance(window_s, bool) or not isinstance(window_s, (int, float)) or not window_s > 0:
            raise ValueError("window_s must be greater than 0")
        self._store = store
        self._limit = limit
        self._window_s = window_s
        self._clock = clock

    @staticmethod
    def _key(client_id, tool):
        return json.dumps([client_id, tool])

    async def allow(self, client_id, tool, timeout=None):
        key = self._key(client_id, tool)
        guard = self._store.lock(key)
        try:
            async with asyncio.timeout(timeout):
                await guard.__aenter__()
        except asyncio.CancelledError:
            return False
        try:
            now = self._clock()
            count = await self._store.count(key, now - self._window_s)
            allowed = count < self._limit
            await self._store.record(key, now, allowed)
            return allowed
        finally:
            await guard.__aexit__(None, None, None)
