from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import AsyncIterator, Mapping, Protocol


class DownloadError(Exception):
    """Raised when a download fails permanently or violates HTTP range semantics."""


@dataclass(frozen=True)
class DownloadStats:
    bytes_written_this_call: int
    total_file_size: int
    attempts_used: int
    resumed: bool
    etag: str | None


class AsyncHTTPResponse(Protocol):
    @property
    def status_code(self) -> int: ...

    @property
    def headers(self) -> Mapping[str, str]: ...

    def iter_bytes(self) -> AsyncIterator[bytes]: ...

    async def aclose(self) -> None: ...


class AsyncHTTPClient(Protocol):
    async def get(self, url: str, headers: Mapping[str, str]) -> AsyncHTTPResponse: ...


_BUFFER_FLUSH_SIZE = 16384


def _lookup_ci(headers: Mapping[str, str], key: str) -> str | None:
    k_lower = key.lower()
    for k, v in headers.items():
        if k.lower() == k_lower:
            return v.strip()
    return None


def _is_strong_validator(etag: str | None) -> bool:
    if not etag:
        return False
    s = etag.strip()
    return len(s) >= 2 and s[0] == '"' and s[-1] == '"' and not s.lower().startswith("w/")


def _parse_206_range(header_val: str | None, expected_start: int) -> int:
    if not header_val or not header_val.startswith("bytes "):
        raise DownloadError("Missing or invalid Content-Range unit")
    spec = header_val[6:].strip()
    if "/" not in spec:
        raise DownloadError("Missing '/' in Content-Range")
    range_part, total_part = spec.split("/", 1)
    if "-" not in range_part or not total_part.isdigit():
        raise DownloadError("Invalid range or total in Content-Range")
    start_str, end_str = range_part.split("-", 1)
    if not (start_str.isdigit() and end_str.isdigit()):
        raise DownloadError("Non-integer bounds in Content-Range")
    start, end, total = int(start_str), int(end_str), int(total_part)
    if start != expected_start or start > end or end != total - 1:
        raise DownloadError("Content-Range bounds mismatch")
    return total


def _parse_416_total(header_val: str | None) -> int | None:
    if not header_val or not header_val.startswith("bytes */"):
        return None
    total_part = header_val[8:].strip()
    if not total_part.isdigit():
        return None
    return int(total_part)


async def _shielded_aclose(resp: AsyncHTTPResponse | None) -> None:
    if resp is None:
        return
    fut = asyncio.ensure_future(resp.aclose())
    was_cancelled = False
    while not fut.done():
        try:
            await asyncio.shield(fut)
        except asyncio.CancelledError:
            was_cancelled = True
    if not fut.cancelled():
        _ = fut.exception()
    if was_cancelled:
        raise asyncio.CancelledError()


async def download_file(
    url: str,
    destination_path: str,
    client: AsyncHTTPClient,
    max_retries: int = 5,
) -> DownloadStats:
    if not isinstance(url, str) or not url.strip():
        raise ValueError("Invalid url")
    if not isinstance(destination_path, str) or not destination_path.strip():
        raise ValueError("Invalid destination_path")
    if not isinstance(max_retries, int) or max_retries < 0:
        raise ValueError("Invalid max_retries")

    dest = Path(destination_path)
    sidecar = Path(f"{destination_path}.etag")

    active_etag: str | None = None
    if sidecar.exists() and dest.exists() and dest.stat().st_size > 0:
        active_etag = sidecar.read_text(encoding="utf-8").strip() or None
    elif sidecar.exists():
        sidecar.unlink(missing_ok=True)

    net_bytes_written = 0
    was_resumed = False
    total_attempts = 1 + max_retries

    for attempt in range(1, total_attempts + 1):
        local_bytes = dest.stat().st_size if dest.exists() else 0
        headers: dict[str, str] = {}
        if local_bytes > 0:
            headers["Range"] = f"bytes={local_bytes}-"
            if _is_strong_validator(active_etag):
                assert active_etag is not None
                headers["If-Range"] = active_etag

        resp: AsyncHTTPResponse | None = None
        buf = bytearray()
        fh = None
        try:
            try:
                resp = await client.get(url, headers)
            except (OSError, TimeoutError, ConnectionError) as err:
                if attempt == total_attempts:
                    raise DownloadError("Transport failure") from err
                continue

            code = resp.status_code
            header_etag = _lookup_ci(resp.headers, "ETag")

            if code == 416:
                total_416 = _parse_416_total(_lookup_ci(resp.headers, "Content-Range"))
                if local_bytes > 0 and total_416 is not None and local_bytes == total_416:
                    sidecar.unlink(missing_ok=True)
                    return DownloadStats(
                        bytes_written_this_call=net_bytes_written,
                        total_file_size=total_416,
                        attempts_used=attempt,
                        resumed=True,
                        etag=header_etag if header_etag is not None else active_etag,
                    )
                raise DownloadError("416 Range Not Satisfiable with mismatched file size")

            if code in (408, 429, 500, 502, 503, 504):
                if attempt == total_attempts:
                    raise DownloadError(f"Server error {code}")
                continue

            if code not in (200, 206):
                raise DownloadError(f"Permanent HTTP error {code}")

            if code == 206:
                if local_bytes == 0:
                    raise DownloadError("206 received without Range request")
                target_size = _parse_206_range(
                    _lookup_ci(resp.headers, "Content-Range"), local_bytes
                )
                if header_etag is not None:
                    active_etag = header_etag
                    if _is_strong_validator(active_etag):
                        sidecar.write_text(active_etag, encoding="utf-8")
                    else:
                        sidecar.unlink(missing_ok=True)
                was_resumed = True
                fh = dest.open("ab")
            else:
                # 200 OK
                cl_str = _lookup_ci(resp.headers, "Content-Length")
                target_size = -1
                if cl_str is not None:
                    if not cl_str.isdigit():
                        raise DownloadError("Invalid Content-Length")
                    target_size = int(cl_str)
                active_etag = header_etag
                if _is_strong_validator(active_etag):
                    assert active_etag is not None
                    sidecar.write_text(active_etag, encoding="utf-8")
                else:
                    sidecar.unlink(missing_ok=True)
                net_bytes_written = 0
                was_resumed = False
                fh = dest.open("wb")

            try:
                async for part in resp.iter_bytes():
                    if not part:
                        continue
                    buf.extend(part)
                    if len(buf) >= _BUFFER_FLUSH_SIZE:
                        fh.write(buf)
                        fh.flush()
                        net_bytes_written += len(buf)
                        buf.clear()
                if buf:
                    fh.write(buf)
                    fh.flush()
                    net_bytes_written += len(buf)
                    buf.clear()
            except (OSError, TimeoutError, ConnectionError) as stream_err:
                if buf and fh and not fh.closed:
                    fh.write(buf)
                    fh.flush()
                    net_bytes_written += len(buf)
                    buf.clear()
                fh.close()
                fh = None
                if attempt == total_attempts:
                    raise DownloadError("Stream error") from stream_err
                continue

            fh.close()
            fh = None

            final_disk_size = dest.stat().st_size
            if target_size != -1:
                if final_disk_size > target_size:
                    raise DownloadError("File exceeded expected target size")
                if final_disk_size < target_size:
                    if attempt == total_attempts:
                        raise DownloadError("Truncated response stream")
                    continue

            sidecar.unlink(missing_ok=True)
            return DownloadStats(
                bytes_written_this_call=net_bytes_written,
                total_file_size=final_disk_size,
                attempts_used=attempt,
                resumed=was_resumed,
                etag=active_etag,
            )
        finally:
            if fh is not None and not fh.closed:
                if buf:
                    fh.write(buf)
                    net_bytes_written += len(buf)
                    buf.clear()
                fh.flush()
                fh.close()
            await _shielded_aclose(resp)

    raise DownloadError("Exhausted retries")
