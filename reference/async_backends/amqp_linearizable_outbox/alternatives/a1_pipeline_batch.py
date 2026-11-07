import asyncio
from collections import defaultdict
from dataclasses import dataclass
from typing import Protocol, runtime_checkable, Sequence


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


class OutboxRelay:
    MAX_ATTEMPTS: int = 5

    def __init__(self, db_store: DBStore, amqp_channel: AMQPChannel) -> None:
        self._db = db_store
        self._channel = amqp_channel
        self._mutex = asyncio.Lock()

    async def relay_pending(self, batch_size: int = 50, timeout: float = 5.0) -> int:
        async with self._mutex:
            raw_records = await self._db.fetch_pending(batch_size)
            if not raw_records:
                return 0

            streams: dict[str, list[OutboxRecord]] = defaultdict(list)
            for rec in sorted(raw_records, key=lambda r: (r.sequence_num, r.record_id)):
                streams[rec.routing_key].append(rec)

            processed: list[str] = []
            failed: list[str] = []
            poisoned: list[str] = []

            async def _process_stream(records: list[OutboxRecord]) -> None:
                for rec in records:
                    if rec.attempt_count >= self.MAX_ATTEMPTS:
                        poisoned.append(rec.record_id)
                        break

                    if self._channel.is_closed:
                        failed.append(rec.record_id)
                        break

                    try:
                        tag = await self._channel.publish(
                            rec.routing_key,
                            rec.payload,
                            {"record_id": rec.record_id, "sequence_num": rec.sequence_num},
                        )
                        ok = await self._channel.wait_confirm(tag, timeout=timeout)
                        if ok:
                            processed.append(rec.record_id)
                        else:
                            failed.append(rec.record_id)
                            break
                    except (asyncio.TimeoutError, RuntimeError):
                        failed.append(rec.record_id)
                        break

            try:
                async with asyncio.TaskGroup() as tg:
                    for stream_records in streams.values():
                        tg.create_task(_process_stream(stream_records))
            except BaseException:
                await asyncio.shield(self._flush_db(processed, failed, poisoned))
                raise

            await asyncio.shield(self._flush_db(processed, failed, poisoned))
            return len(processed)

    async def _flush_db(
        self,
        processed: Sequence[str],
        failed: Sequence[str],
        poisoned: Sequence[str],
    ) -> None:
        if not processed and not failed and not poisoned:
            return
        await self._db.begin_transaction()
        try:
            if processed:
                await self._db.mark_processed(list(processed))
            if failed:
                await self._db.increment_attempts(list(failed))
            if poisoned:
                await self._db.mark_poisoned(list(poisoned))
            await self._db.commit_transaction()
        except BaseException:
            await self._db.rollback_transaction()
            raise

    async def handle_delivery(self, message: BrokerDelivery) -> bool:
        async with self._mutex:
            current_seq = await self._db.get_high_water_mark(message.routing_key)
            if message.sequence_num <= current_seq:
                if not self._channel.is_closed:
                    try:
                        await self._channel.ack(message.delivery_tag)
                    except RuntimeError:
                        pass
                return False

            if message.sequence_num > current_seq + 1:
                if not self._channel.is_closed:
                    try:
                        await self._channel.nack(message.delivery_tag, requeue=True)
                    except RuntimeError:
                        pass
                return False

            await self._db.begin_transaction()
            try:
                await self._db.update_high_water_mark(
                    message.routing_key, message.sequence_num
                )
                await self._db.commit_transaction()
            except BaseException:
                await self._db.rollback_transaction()
                raise

            if not self._channel.is_closed:
                try:
                    await self._channel.ack(message.delivery_tag)
                except RuntimeError:
                    pass
            return True
