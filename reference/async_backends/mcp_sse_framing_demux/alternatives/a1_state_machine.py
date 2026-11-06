import codecs
from collections.abc import AsyncIterable, AsyncIterator
from dataclasses import dataclass
from enum import IntEnum


@dataclass(frozen=True)
class SseEvent:
    data: str
    event: str = "message"
    id: str | None = None
    retry: int | None = None


class _LexerState(IntEnum):
    LINE_START = 0
    COMMENT = 1
    FIELD = 2
    AFTER_COLON = 3
    VALUE = 4
    AFTER_CR = 5


async def decode_sse_stream(
    byte_stream: AsyncIterable[bytes],
) -> AsyncIterator[SseEvent]:
    decoder = codecs.getincrementaldecoder("utf-8")(errors="strict")
    state = _LexerState.LINE_START
    bom_checked = False

    field_chars: list[str] = []
    value_chars: list[str] = []

    data_lines: list[str] = []
    event_type: str = "message"
    event_id: str | None = None
    event_retry: int | None = None

    def commit_field() -> None:
        nonlocal event_type, event_id, event_retry
        field = "".join(field_chars)
        value = "".join(value_chars)
        field_chars.clear()
        value_chars.clear()

        if field == "data":
            data_lines.append(value)
        elif field == "event":
            event_type = value if value else "message"
        elif field == "id":
            if "\x00" not in value:
                event_id = value
        elif field == "retry":
            if value and value.isascii() and value.isdigit():
                event_retry = int(value)

    def dispatch_event() -> SseEvent | None:
        nonlocal event_type, event_id, event_retry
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

    iterator = aiter(byte_stream)
    try:
        async for chunk in iterator:
            if not chunk:
                continue
            text = decoder.decode(chunk, final=False)
            if not text:
                continue

            idx = 0
            n = len(text)
            if not bom_checked:
                bom_checked = True
                if text[0] == "\ufeff":
                    idx = 1

            while idx < n:
                ch = text[idx]
                idx += 1

                if state == _LexerState.AFTER_CR:
                    state = _LexerState.LINE_START
                    if ch == "\n":
                        continue

                if state == _LexerState.LINE_START:
                    if ch == "\r":
                        ev = dispatch_event()
                        if ev is not None:
                            yield ev
                        state = _LexerState.AFTER_CR
                    elif ch == "\n":
                        ev = dispatch_event()
                        if ev is not None:
                            yield ev
                        state = _LexerState.LINE_START
                    elif ch == ":":
                        state = _LexerState.COMMENT
                    else:
                        field_chars.append(ch)
                        state = _LexerState.FIELD

                elif state == _LexerState.COMMENT:
                    if ch == "\r":
                        state = _LexerState.AFTER_CR
                    elif ch == "\n":
                        state = _LexerState.LINE_START

                elif state == _LexerState.FIELD:
                    if ch == ":":
                        state = _LexerState.AFTER_COLON
                    elif ch == "\r":
                        commit_field()
                        state = _LexerState.AFTER_CR
                    elif ch == "\n":
                        commit_field()
                        state = _LexerState.LINE_START
                    else:
                        field_chars.append(ch)

                elif state == _LexerState.AFTER_COLON:
                    if ch == " ":
                        state = _LexerState.VALUE
                    elif ch == "\r":
                        commit_field()
                        state = _LexerState.AFTER_CR
                    elif ch == "\n":
                        commit_field()
                        state = _LexerState.LINE_START
                    else:
                        value_chars.append(ch)
                        state = _LexerState.VALUE

                elif state == _LexerState.VALUE:
                    if ch == "\r":
                        commit_field()
                        state = _LexerState.AFTER_CR
                    elif ch == "\n":
                        commit_field()
                        state = _LexerState.LINE_START
                    else:
                        value_chars.append(ch)

        # Ensure incomplete UTF-8 raises UnicodeDecodeError
        decoder.decode(b"", final=True)
    finally:
        for obj in (iterator, byte_stream):
            aclose = getattr(obj, "aclose", None)
            if callable(aclose):
                await aclose()
                break
