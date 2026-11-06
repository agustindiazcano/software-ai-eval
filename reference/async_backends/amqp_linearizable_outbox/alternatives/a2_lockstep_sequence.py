import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from enum import Enum, auto
from typing import AsyncIterator, Protocol, runtime_checkable, Sequence


@dataclass(frozen=True)
class OutboxRecord:
    record_id: str
    routing_key: str
    payload: bytes
    sequence_num: int
    attempt_count: int = 0


@dataclass(frozen=True)
class BrokerDelivery:
    delivery_tag: int
    record_id: str
    routing_key: str
    payload: bytes
    sequence_num: int
    redelivered: bool = False


@runtime_checkable
class DBStore(Protocol):
    async def begin_transaction(self) -> None: ...
    async def commit_transaction(self) -> None: ...
    async def rollback_transaction(self) -> None: ...

    async def fetch_pending(self, limit: int) -> list[OutboxRecord]: ...
    async def mark_processed(self, record_ids: Sequence[str]) -> None: ...
    async def increment_attempts(self, record_ids: Sequence[str]) -> None: ...
    async def mark_poisoned(self, record_ids: Sequence[str]) -> None: ...

    async def get_high_water_mark(self, routing_key: str) -> int: ...
    async def update_high_water_mark(self, routing_key: str, sequence_num: int) -> None: ...


@runtime_checkable
class AMQPChannel(Protocol):
    @property
    def is_closed(self) -> bool: ...

    async def publish(
        self,
        routing_key: str,
        payload: bytes,
        headers: dict[str, str | int],
    ) -> int: ...

    async def wait_confirm(self, delivery_tag: int, timeout: float) -> bool: ...
    async def ack(self, delivery_tag: int) -> None: ...
    async def nack(self, delivery_tag: int, requeue: bool = True) -> None: ...


class StreamState(Enum):
    ACTIVE = auto()
    HALTED = auto()


class OutboxRelay:
    MAX_ATTEMPTS: int = 5

    def __init__(self, db_store: DBStore, amqp_channel: AMQPChannel) -> None:
        self._db = db_store
        self._channel = amqp_channel
        self._lock = asyncio.Semaphore(1)

    @asynccontextmanager
    async def _atomic_tx(self) -> AsyncIterator[None]:
        await self._db.begin_transaction()
        try:
            yield
        except BaseException:
            await self._db.rollback_transaction()
            raise
        else:
            await self._db.commit_transaction()

    async def relay_pending(self, batch_size: int = 50, timeout: float = 5.0) -> int:
        async with self._lock:
            pending = await self._db.fetch_pending(batch_size)
            if not pending:
                return 0

            ordered = sorted(pending, key=lambda x: (x.sequence_num, x.record_id))
            stream_states: dict[str, StreamState] = {}
            buckets: dict[str, list[str]] = {"ok": [], "retry": [], "dead": []}

            async def _commit_buckets() -> None:
                if not any(buckets.values()):
                    return
                async with self._atomic_tx():
                    if buckets["ok"]:
                        await self._db.mark_processed(buckets["ok"])
                    if buckets["retry"]:
                        await self._db.increment_attempts(buckets["retry"])
                    if buckets["dead"]:
                        await self._db.mark_poisoned(buckets["dead"])

            try:
                for item in ordered:
                    state = stream_states.get(item.routing_key, StreamState.ACTIVE)
                    if state is StreamState.HALTED:
                        continue

                    if item.attempt_count >= self.MAX_ATTEMPTS:
                        buckets["dead"].append(item.record_id)
                        stream_states[item.routing_key] = StreamState.HALTED
                        continue

                    ok = await self._transmit_one(item, timeout)
                    if ok:
                        buckets["ok"].append(item.record_id)
                    else:
                        buckets["retry"].append(item.record_id)
                        stream_states[item.routing_key] = StreamState.HALTED
            except BaseException:
                await asyncio.shield(_commit_buckets())
                raise

            await asyncio.shield(_commit_buckets())
            return len(buckets["ok"])

    async def _transmit_one(self, item: OutboxRecord, timeout: float) -> bool:
        if self._channel.is_closed:
            return False
        try:
            dtag = await self._channel.publish(
                item.routing_key,
                item.payload,
                {"record_id": item.record_id, "sequence_num": item.sequence_num},
            )
            return await self._channel.wait_confirm(dtag, timeout=timeout)
        except (asyncio.TimeoutError, RuntimeError):
            return False

    async def handle_delivery(self, message: BrokerDelivery) -> bool:
        async with self._lock:
            hwm = await self._db.get_high_water_mark(message.routing_key)
            delta = message.sequence_num - hwm

            if delta <= 0:
                await self._try_channel_op(self._channel.ack, message.delivery_tag)
                return False
            elif delta == 1:
                async with self._atomic_tx():
                    await self._db.update_high_water_mark(
                        message.routing_key, message.sequence_num
                    )
                await self._try_channel_op(self._channel.ack, message.delivery_tag)
                return True
            else:
                await self._try_channel_op(
                    self._channel.nack, message.delivery_tag, True
                )
                return False

    async def _try_channel_op(self, func, *args) -> None:
        if self._channel.is_closed:
            return
        try:
            await func(*args)
        except RuntimeError:
            return
