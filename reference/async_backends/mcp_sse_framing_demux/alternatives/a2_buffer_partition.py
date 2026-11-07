from collections.abc import AsyncIterable, AsyncIterator
from dataclasses import dataclass


@dataclass(frozen=True)
class SseEvent:
    data: str
    event: str = "message"
    id: str | None = None
    retry: int | None = None


async def decode_sse_stream(
    byte_stream: AsyncIterable[bytes],
) -> AsyncIterator[SseEvent]:
    raw_buf = bytearray()
    swallow_lf = False
    bom_checked = False

    data_lines: list[str] = []
    event_type: str = "message"
    event_id: str | None = None
    event_retry: int | None = None

    def handle_line(raw_line: bytes) -> SseEvent | None:
        nonlocal bom_checked, event_type, event_id, event_retry
        if not bom_checked:
            bom_checked = True
            if raw_line.startswith(b"\xef\xbb\xbf"):
                raw_line = raw_line[3:]

        line = raw_line.decode("utf-8", errors="strict")
        if not line:
            if not data_lines:
                event_type = "message"
                event_id = None
                event_retry = None
                return None
            ev = SseEvent(
                data="\n".join(data_lines),
                event=event_type,
                id=event_id,
                retry=event_retry,
            )
            data_lines.clear()
            event_type = "message"
            event_id = None
            event_retry = None
            return ev

        if line.startswith(":"):
            return None

        field, sep, value = line.partition(":")
        if sep and value.startswith(" "):
            value = value[1:]

        if field == "data":
            data_lines.append(value)
        elif field == "event":
            event_type = value if value else "message"
        elif field == "id":
            if "\x00" not in value:
                event_id = value
        elif field == "retry":
            if value.isascii() and value.isdigit():
                event_retry = int(value)

        return None

    iterator = aiter(byte_stream)
    try:
        async for chunk in iterator:
            if not chunk:
                continue

            if swallow_lf:
                swallow_lf = False
                if chunk.startswith(b"\n"):
                    chunk = chunk[1:]
                    if not chunk:
                        continue

            raw_buf.extend(chunk)

            idx = 0
            n = len(raw_buf)
            start = 0
            while idx < n:
                b = raw_buf[idx]
                if b == 0x0D:  # \r
                    line_bytes = bytes(raw_buf[start:idx])
                    if idx + 1 < n:
                        if raw_buf[idx + 1] == 0x0A:
                            idx += 2
                        else:
                            idx += 1
                    else:
                        swallow_lf = True
                        idx += 1
                    start = idx
                    ev = handle_line(line_bytes)
                    if ev is not None:
                        yield ev
                elif b == 0x0A:  # \n
                    line_bytes = bytes(raw_buf[start:idx])
                    idx += 1
                    start = idx
                    ev = handle_line(line_bytes)
                    if ev is not None:
                        yield ev
                else:
                    idx += 1

            if start > 0:
                del raw_buf[:start]

        # At EOF, validate that any trailing bytes in raw_buf are valid UTF-8
        if raw_buf:
            bytes(raw_buf).decode("utf-8", errors="strict")
    finally:
        for obj in (iterator, byte_stream):
            aclose = getattr(obj, "aclose", None)
            if callable(aclose):
                await aclose()
                break
