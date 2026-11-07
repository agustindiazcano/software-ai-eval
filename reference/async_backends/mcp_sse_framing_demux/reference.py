import codecs
from collections.abc import AsyncIterable, AsyncIterator
from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True)
class SseEvent:
    data: str
    event: str = "message"
    id: str | None = None
    retry: int | None = None


_ASCII_DIGITS: Final[frozenset[str]] = frozenset("0123456789")


def _is_ascii_digits(val: str) -> bool:
    return bool(val) and all(ch in _ASCII_DIGITS for ch in val)


async def decode_sse_stream(
    byte_stream: AsyncIterable[bytes],
) -> AsyncIterator[SseEvent]:
    decoder = codecs.getincrementaldecoder("utf-8")(errors="strict")
    buffer = ""
    pending_cr = False
    bom_checked = False

    data_lines: list[str] = []
    event_type: str = "message"
    event_id: str | None = None
    event_retry: int | None = None

    def reset_event_state() -> None:
        nonlocal event_type, event_id, event_retry
        data_lines.clear()
        event_type = "message"
        event_id = None
        event_retry = None

    def process_line(line: str) -> SseEvent | None:
        nonlocal event_type, event_id, event_retry
        if not line:
            if not data_lines:
                reset_event_state()
                return None
            ev = SseEvent(
                data="\n".join(data_lines),
                event=event_type,
                id=event_id,
                retry=event_retry,
            )
            reset_event_state()
            return ev

        if line.startswith(":"):
            return None

        colon_idx = line.find(":")
        if colon_idx == -1:
            field = line
            value = ""
        else:
            field = line[:colon_idx]
            value = line[colon_idx + 1 :]
            if value.startswith(" "):
                value = value[1:]

        if field == "data":
            data_lines.append(value)
        elif field == "event":
            event_type = value if value else "message"
        elif field == "id":
            if "\x00" not in value:
                event_id = value
        elif field == "retry":
            if _is_ascii_digits(value):
                event_retry = int(value)

        return None

    iterator = aiter(byte_stream)
    try:
        async for chunk in iterator:
            if not chunk:
                continue

            text = decoder.decode(chunk, final=False)
            if not text:
                continue

            if not bom_checked:
                bom_checked = True
                if text.startswith("\ufeff"):
                    text = text[1:]
                    if not text:
                        continue

            if pending_cr:
                pending_cr = False
                if text.startswith("\n"):
                    text = text[1:]
                    if not text:
                        continue

            buffer += text

            # Scan buffer for \r\n, \n, or \r
            start = 0
            buf_len = len(buffer)
            i = 0
            while i < buf_len:
                ch = buffer[i]
                if ch == "\r":
                    line = buffer[start:i]
                    if i + 1 < buf_len:
                        if buffer[i + 1] == "\n":
                            i += 2
                        else:
                            i += 1
                    else:
                        pending_cr = True
                        i += 1
                    start = i
                    ev = process_line(line)
                    if ev is not None:
                        yield ev
                elif ch == "\n":
                    line = buffer[start:i]
                    i += 1
                    start = i
                    ev = process_line(line)
                    if ev is not None:
                        yield ev
                else:
                    i += 1

            buffer = buffer[start:]

        # Validate that no incomplete UTF-8 sequences remain at EOF.
        tail = decoder.decode(b"", final=True)
        if tail:
            if not bom_checked:
                bom_checked = True
                if tail.startswith("\ufeff"):
                    tail = tail[1:]
            if pending_cr and tail.startswith("\n"):
                tail = tail[1:]
            buffer += tail

        # Process any complete lines that might have arrived in tail,
        # but never dispatch an unterminated trailing line or non-empty-line-terminated block.
        start = 0
        buf_len = len(buffer)
        i = 0
        while i < buf_len:
            ch = buffer[i]
            if ch == "\r":
                line = buffer[start:i]
                if i + 1 < buf_len and buffer[i + 1] == "\n":
                    i += 2
                else:
                    i += 1
                start = i
                ev = process_line(line)
                if ev is not None:
                    yield ev
            elif ch == "\n":
                line = buffer[start:i]
                i += 1
                start = i
                ev = process_line(line)
                if ev is not None:
                    yield ev
            else:
                i += 1
    finally:
        aclose = getattr(iterator, "aclose", None)
        if callable(aclose):
            await aclose()
        elif iterator is not byte_stream:
            stream_aclose = getattr(byte_stream, "aclose", None)
            if callable(stream_aclose):
                await stream_aclose()
