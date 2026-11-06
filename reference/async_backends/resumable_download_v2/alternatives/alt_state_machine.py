from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from enum import Enum, auto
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


class _State(Enum):
    PREPARE_REQUEST = auto()
    HANDLE_RESPONSE = auto()
    RETRY_DECISION = auto()
    COMPLETED = auto()


class _DownloaderMachine:
    def __init__(
        self,
        url: str,
        destination_path: str,
        client: AsyncHTTPClient,
        max_retries: int,
    ) -> None:
        self.url = url
        self.dest = destination_path
        self.sidecar = f"{destination_path}.etag"
        self.client = client
        self.max_attempts = 1 + max_retries

        self.state = _State.PREPARE_REQUEST
        self.attempts_used = 0
        self.bytes_written_this_call = 0
        self.resumed = False
        self.final_size = 0
        self.etag: str | None = self._load_initial_etag()
        self.last_error: Exception | None = None
        self.current_response: AsyncHTTPResponse | None = None
        self.local_offset = 0

    def _load_initial_etag(self) -> str | None:
        if not os.path.exists(self.dest) or os.path.getsize(self.dest) == 0:
            self._delete_sidecar()
            return None
        if os.path.exists(self.sidecar):
            try:
                with open(self.sidecar, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                    return content if content else None
            except OSError:
                return None
        return None

    def _save_sidecar(self) -> None:
        if self._is_strong(self.etag):
            assert self.etag is not None
            with open(self.sidecar, "w", encoding="utf-8") as f:
                f.write(self.etag)
        else:
            self._delete_sidecar()

    def _delete_sidecar(self) -> None:
        try:
            from pathlib import Path
            Path(self.sidecar).unlink(missing_ok=True)
        except OSError:
            pass

    @staticmethod
    def _is_strong(etag: str | None) -> bool:
        if not etag:
            return False
        s = etag.strip()
        return len(s) >= 2 and s.startswith('"') and s.endswith('"') and not s.lower().startswith("w/")

    @staticmethod
    def _header(headers: Mapping[str, str], name: str) -> str | None:
        low = name.lower()
        for k, v in headers.items():
            if k.lower() == low:
                return v.strip()
        return None

    async def _close_active_response(self) -> None:
        resp = self.current_response
        self.current_response = None
        if resp is None:
            return
        task = asyncio.ensure_future(resp.aclose())
        re_cancelled = False
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                re_cancelled = True
        if not task.cancelled():
            _ = task.exception()
        if re_cancelled:
            raise asyncio.CancelledError()

    async def run(self) -> DownloadStats:
        try:
            while self.state != _State.COMPLETED:
                if self.state == _State.PREPARE_REQUEST:
                    await self._step_prepare_request()
                elif self.state == _State.HANDLE_RESPONSE:
                    try:
                        await self._step_handle_response()
                    finally:
                        await self._close_active_response()
                elif self.state == _State.RETRY_DECISION:
                    self._step_retry_decision()
        finally:
            await self._close_active_response()

        self._delete_sidecar()
        return DownloadStats(
            bytes_written_this_call=self.bytes_written_this_call,
            total_file_size=self.final_size,
            attempts_used=self.attempts_used,
            resumed=self.resumed,
            etag=self.etag,
        )

    async def _step_prepare_request(self) -> None:
        self.attempts_used += 1
        self.local_offset = os.path.getsize(self.dest) if os.path.exists(self.dest) else 0
        req_headers: dict[str, str] = {}
        if self.local_offset > 0:
            req_headers["Range"] = f"bytes={self.local_offset}-"
            if self._is_strong(self.etag):
                assert self.etag is not None
                req_headers["If-Range"] = self.etag

        try:
            self.current_response = await self.client.get(self.url, req_headers)
            self.state = _State.HANDLE_RESPONSE
        except (OSError, TimeoutError, ConnectionError) as exc:
            self.last_error = exc
            self.state = _State.RETRY_DECISION

    async def _step_handle_response(self) -> None:
        assert self.current_response is not None
        resp = self.current_response
        status = resp.status_code
        resp_etag = self._header(resp.headers, "ETag")

        if status == 416:
            cr = self._header(resp.headers, "Content-Range")
            if self.local_offset > 0 and cr and cr.startswith("bytes */"):
                total_str = cr[8:].strip()
                if total_str.isdigit() and int(total_str) == self.local_offset:
                    if resp_etag is not None:
                        self.etag = resp_etag
                    self.final_size = self.local_offset
                    self.resumed = True
                    self.state = _State.COMPLETED
                    return
            raise DownloadError("416 Range Not Satisfiable")

        if status in (408, 429, 500, 502, 503, 504):
            self.last_error = DownloadError(f"Transient HTTP {status}")
            self.state = _State.RETRY_DECISION
            return

        if status == 200:
            cl = self._header(resp.headers, "Content-Length")
            expected: int | None = None
            if cl is not None:
                if not cl.isdigit():
                    raise DownloadError("Invalid Content-Length")
                expected = int(cl)

            self.etag = resp_etag
            self._save_sidecar()
            self.bytes_written_this_call = 0
            self.resumed = False

            ok = await self._stream_to_disk(resp, mode="wb")
            if not ok:
                self.state = _State.RETRY_DECISION
                return

            actual = os.path.getsize(self.dest)
            if expected is not None:
                if actual > expected:
                    raise DownloadError("200 OK body exceeded Content-Length")
                if actual < expected:
                    self.last_error = DownloadError("200 OK body truncated")
                    self.state = _State.RETRY_DECISION
                    return

            self.final_size = actual
            self.state = _State.COMPLETED
            return

        if status == 206:
            if self.local_offset == 0:
                raise DownloadError("Unexpected 206 with local_offset == 0")
            cr = self._header(resp.headers, "Content-Range")
            total = self._validate_206_cr(cr, self.local_offset)
            if resp_etag is not None:
                self.etag = resp_etag
                self._save_sidecar()
            self.resumed = True

            ok = await self._stream_to_disk(resp, mode="ab")
            if not ok:
                self.state = _State.RETRY_DECISION
                return

            actual = os.path.getsize(self.dest)
            if actual > total:
                raise DownloadError("206 body exceeded total size")
            if actual < total:
                self.last_error = DownloadError("206 body truncated")
                self.state = _State.RETRY_DECISION
                return

            self.final_size = total
            self.state = _State.COMPLETED
            return

        raise DownloadError(f"Unhandled HTTP status {status}")

    async def _stream_to_disk(self, resp: AsyncHTTPResponse, mode: str) -> bool:
        f = open(self.dest, mode)
        try:
            async for chunk in resp.iter_bytes():
                if chunk:
                    f.write(chunk)
                    f.flush()
                    self.bytes_written_this_call += len(chunk)
            return True
        except (OSError, TimeoutError, ConnectionError) as exc:
            self.last_error = exc
            return False
        finally:
            f.flush()
            f.close()

    @staticmethod
    def _validate_206_cr(cr: str | None, offset: int) -> int:
        if not cr or not cr.startswith("bytes "):
            raise DownloadError("Missing Content-Range")
        body = cr[6:].strip()
        if "/" not in body:
            raise DownloadError("Malformed Content-Range")
        span, total_s = body.split("/", 1)
        if "-" not in span or not total_s.isdigit():
            raise DownloadError("Malformed Content-Range numbers")
        s_str, e_str = span.split("-", 1)
        if not (s_str.isdigit() and e_str.isdigit()):
            raise DownloadError("Malformed Content-Range bounds")
        s, e, total = int(s_str), int(e_str), int(total_s)
        if s != offset or s > e or e != total - 1:
            raise DownloadError("Content-Range offset mismatch")
        return total

    def _step_retry_decision(self) -> None:
        if self.attempts_used >= self.max_attempts:
            if self.last_error is not None:
                raise DownloadError("Retries exhausted") from self.last_error
            raise DownloadError("Retries exhausted")
        self.state = _State.PREPARE_REQUEST


async def download_file(
    url: str,
    destination_path: str,
    client: AsyncHTTPClient,
    max_retries: int = 5,
) -> DownloadStats:
    if not isinstance(url, str) or not url.strip():
        raise ValueError("url must be a non-empty string")
    if not isinstance(destination_path, str) or not destination_path.strip():
        raise ValueError("destination_path must be a non-empty string")
    if not isinstance(max_retries, int) or max_retries < 0:
        raise ValueError("max_retries must be >= 0")

    machine = _DownloaderMachine(url, destination_path, client, max_retries)
    return await machine.run()
