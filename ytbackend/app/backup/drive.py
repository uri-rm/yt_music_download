import asyncio
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Protocol
from dataclasses import dataclass
from typing import AsyncIterator, Awaitable, Callable

import httpx
from google.auth.transport.requests import Request

SCOPES = ["https://www.googleapis.com/auth/drive"]
TOKEN_URI = "https://oauth2.googleapis.com/token"
log = logging.getLogger("drive")


@dataclass
class DriveFile:
    id: str
    name: str
    size: int
    mimeType: str


@dataclass
class DriveStream:
    status: int
    headers: dict[str, str]
    chunks: AsyncIterator[bytes]
    close: Callable[[], Awaitable[None]] | None = None


class BackupService(Protocol):
    async def upload(self, path: Path, name: str) -> str:
        """Sube el archivo y devuelve el ID del archivo en el destino."""
        ...

    async def list_files(self) -> list[DriveFile]: ...
    async def stream_file(
        self, file_id: str, range_header: str | None = None
    ) -> DriveStream: ...


class GoogleDriveBackupService:
    def __init__(
        self,
        client_id: str,
        client_secret: str,
        refresh_token: str,
        folder_id: str,
        chunk_size: int = 8 * 1024 * 1024,
        stream_chunk_kb: int = 1024,
        max_streams: int = 3,
    ):
        self.client_id = client_id
        self.client_secret = client_secret
        self.refresh_token = refresh_token
        self.folder_id = folder_id
        self.chunk_size = chunk_size
        self.stream_chunk_kb = stream_chunk_kb
        self.stream_semaphore = asyncio.Semaphore(max_streams)
        self._token_lock = asyncio.Lock()
        self._credentials = None

    def _build_service(self):
        # Imports aquí: los tests no necesitan las libs de Google.
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = Credentials(
            token=None,
            refresh_token=self.refresh_token,
            token_uri=TOKEN_URI,
            client_id=self.client_id,
            client_secret=self.client_secret,
            scopes=SCOPES,
        )
        # El access_token se refresca solo al primer request.
        return build("drive", "v3", credentials=creds, cache_discovery=False)

    def _upload_sync(self, path: Path, name: str) -> str:
        from googleapiclient.http import MediaFileUpload
        suffix = path.suffix.lower()
        mimetype = "audio/mpeg" if suffix == ".mp3" else "video/mp4" if suffix == ".mp4" else "application/octet-stream"

        size_bytes = path.stat().st_size
        log.info(
            "drive upload start: file=%s bytes=%s",
            name,
            size_bytes,
        )
        try:
            service = self._build_service()  # un cliente por subida (httplib2 no es thread-safe)
            media = MediaFileUpload(str(path), mimetype=mimetype, resumable=True, chunksize=self.chunk_size)
            request = service.files().create(
                body={"name": name, "parents": [self.folder_id]}, media_body=media, fields="id"
            )
            response = None
            while response is None:
                status, response = request.next_chunk(num_retries=3)
                if status is not None:
                    progress = getattr(status, "progress", None)
                    if callable(progress):
                        percent = max(0.0, min(progress() * 100.0, 100.0))
                        log.debug(
                            "drive upload chunk: file=%s percent=%.1f",
                            name,
                            percent,
                        )
            file_id = response["id"]
            log.info(
                "drive upload ok: file=%s drive_file_id=%s bytes=%s",
                name,
                file_id,
                size_bytes,
            )
            return file_id
        except Exception as exc:
            status_code = getattr(getattr(exc, "resp", None), "status", None)
            reason = getattr(getattr(exc, "resp", None), "reason", None)
            if status_code is not None:
                log.error(
                    "drive upload http error: file=%s status=%s reason=%s",
                    name,
                    status_code,
                    reason or "unknown",
                )
            else:
                log.exception(
                    "drive upload failed unexpectedly: file=%s exception_type=%s",
                    name,
                    type(exc).__name__,
                )
            raise

    async def upload(self, path: Path, name: str) -> str:
        return await asyncio.to_thread(self._upload_sync, path, name)

    async def list_files(self) -> list[DriveFile]:
        def _list_sync() -> list[DriveFile]:
            service = self._build_service()
            files: list[DriveFile] = []
            page_token = None
            while True:
                result = service.files().list(
                    q=f"'{self.folder_id}' in parents and trashed=false",
                    pageSize=1000,
                    fields="nextPageToken,files(id,name,size,mimeType)",
                    pageToken=page_token,
                ).execute()
                for item in result.get("files", []):
                    name = str(item.get("name") or "")
                    if name.lower().endswith((".mp3", ".m4a", ".mp4")):
                        files.append(DriveFile(
                            id=str(item["id"]),
                            name=name,
                            size=int(item.get("size") or 0),
                            mimeType=str(item.get("mimeType") or ""),
                        ))
                page_token = result.get("nextPageToken")
                if not page_token:
                    break
            return files
        return await asyncio.to_thread(_list_sync)

    async def _access_token(self, force_refresh: bool = False) -> str:
        async with self._token_lock:
            try:
                from google.oauth2.credentials import Credentials
                if self._credentials is None:
                    self._credentials = Credentials(
                        token=None,
                        refresh_token=self.refresh_token,
                        token_uri=TOKEN_URI,
                        client_id=self.client_id,
                        client_secret=self.client_secret,
                        scopes=SCOPES,
                    )
                creds = self._credentials
                expiry = creds.expiry
                if expiry is not None and expiry.tzinfo is None:
                    expiry = expiry.replace(tzinfo=timezone.utc)
                needs_refresh = expiry is not None and expiry <= datetime.now(timezone.utc) + timedelta(minutes=1)
                if force_refresh or not creds.token or needs_refresh:
                    await asyncio.to_thread(creds.refresh, Request())
                    refreshed_expiry = getattr(creds, "expiry", None)
                    if refreshed_expiry is not None and refreshed_expiry.tzinfo is None:
                        refreshed_expiry = refreshed_expiry.replace(tzinfo=timezone.utc)
                    expiry_text = (
                        refreshed_expiry.isoformat()
                        if refreshed_expiry is not None
                        else "unknown"
                    )
                    log.info(
                        "token refreshed: expiry=%s",
                        expiry_text,
                    )
                return creds.token
            except Exception as exc:
                log.exception(
                    "token refresh failed: exception_type=%s",
                    type(exc).__name__,
                )
                raise

    async def stream_file(
        self, file_id: str, range_header: str | None = None
    ) -> DriveStream:
        await self.stream_semaphore.acquire()
        client = httpx.AsyncClient()
        context = None
        try:
            token = await self._access_token()
            headers = {"Authorization": f"Bearer {token}"}
            if range_header:
                headers["Range"] = range_header
            url = f"https://www.googleapis.com/drive/v3/files/{file_id}?alt=media"
            context = client.stream("GET", url, headers=headers)
            response = await context.__aenter__()
            if response.status_code == 401:
                await context.__aexit__(None, None, None)
                await client.aclose()
                client = httpx.AsyncClient()
                token = await self._access_token(force_refresh=True)
                headers["Authorization"] = f"Bearer {token}"
                context = client.stream("GET", url, headers=headers)
                response = await context.__aenter__()

            if response.status_code >= 400:
                reason = getattr(response, "reason_phrase", None) or "unknown"
                log.error(
                    "drive http error: status=%s reason=%s",
                    response.status_code,
                    reason,
                )

            relevant = {
                key.lower(): value
                for key, value in response.headers.items()
                if key.lower() in {"content-length", "content-range", "content-type", "retry-after"}
            }

            closed = False
            async def close_stream():
                nonlocal closed
                if closed:
                    return
                closed = True
                await context.__aexit__(None, None, None)
                await client.aclose()
                self.stream_semaphore.release()

            async def chunks():
                try:
                    async for chunk in response.aiter_bytes(
                        chunk_size=self.stream_chunk_kb * 1024
                    ):
                        yield chunk
                finally:
                    await close_stream()

            return DriveStream(
                status=response.status_code,
                headers=relevant,
                chunks=chunks(),
                close=close_stream,
            )
        except Exception as exc:
            status_code = getattr(getattr(exc, "response", None), "status_code", None)
            reason = getattr(getattr(exc, "response", None), "reason_phrase", None)
            if status_code is not None:
                log.error(
                    "drive http error: status=%s reason=%s",
                    status_code,
                    reason or "unknown",
                )
            else:
                log.exception(
                    "drive streaming failed unexpectedly: exception_type=%s",
                    type(exc).__name__,
                )
            if context is not None:
                try:
                    await context.__aexit__(None, None, None)
                except Exception:
                    pass
            await client.aclose()
            self.stream_semaphore.release()
            raise
