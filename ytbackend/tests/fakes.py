from pathlib import Path
from typing import Any, Sequence

from app.domain.models import Download, DownloadStatus, utcnow
from app.repositories.downloads import INCOMPLETE
from app.services.downloader import DownloadedMedia


class InMemoryDownloadRepository:
    def __init__(self):
        self.items: dict[str, Download] = {}

    async def add(self, download: Download) -> Download:
        self.items[download.id] = download.model_copy(deep=True)
        return download

    async def get(self, download_id: str) -> Download | None:
        item = self.items.get(download_id)
        return item.model_copy(deep=True) if item else None

    async def update(self, download_id: str, *, inc: dict[str, int] | None = None, **fields: Any):
        item = self.items.get(download_id)
        if item is None:
            return None
        for key, value in fields.items():
            setattr(item, key, value)
        for key, value in (inc or {}).items():
            setattr(item, key, getattr(item, key) + value)
        item.updated_at = utcnow()
        return item.model_copy(deep=True)

    async def list(self, device_id: str | None = None, limit: int = 50):
        items = [i for i in self.items.values() if device_id in (None, i.device_id)]
        return sorted(items, key=lambda i: i.created_at, reverse=True)[:limit]

    async def list_incomplete(self):
        return [i.model_copy(deep=True) for i in self.items.values() if i.status in INCOMPLETE]


class FakeDownloader:
    def __init__(self):
        self.fail = False
        self.fail_thumbnail = False
        self.calls: list[str] = []

    async def download(self, url: str, workdir: Path) -> DownloadedMedia:
        self.calls.append(url)
        if self.fail:
            raise RuntimeError("boom: descarga falló")
        workdir.mkdir(parents=True, exist_ok=True)
        audio = workdir / "part0.m4a"
        audio.write_bytes(b"AUDIO")
        thumbnail = None
        if not self.fail_thumbnail:
            thumbnail = workdir / "thumbnail.jpg"
            thumbnail.write_bytes(b"JPEG")
        return DownloadedMedia(
            title="Test Video", video_id="abc123", duration=1.0,
            parts=[audio], thumbnail=thumbnail,
        )


class FakeProcessor:
    async def to_mp3(
        self, source: Path, output: Path, *, title: str, thumbnail: Path | None = None
    ) -> None:
        output.write_bytes(b"FAKE_MP3")


class FakeBackupService:
    def __init__(self):
        self.fail = False
        self.calls: list[tuple[Path, str]] = []

    async def upload(self, path: Path, name: str) -> str:
        if self.fail:
            raise RuntimeError("drive no disponible")
        self.calls.append((path, name))
        return f"drive-file-{len(self.calls)}"
