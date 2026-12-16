from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.domain.models import BackupStatus, DeliveryStatus, Download, DownloadStatus
from app.utils.validators import DEVICE_ID_PATTERN, validate_youtube_url
from pathlib import Path


def file_url_for(download_id: str) -> str:
    return f"/api/v1/downloads/{download_id}/file"


def thumbnail_url_for(download_id: str) -> str:
    return f"/api/v1/downloads/{download_id}/thumbnail"


def file_ext_for(download: Download) -> str:
    if download.file_path:
        return Path(download.file_path).suffix.lower().lstrip(".") or "mp4"
    return "mp4"


class DownloadCreate(BaseModel):
    url: str
    device_id: str = Field(pattern=DEVICE_ID_PATTERN, examples=["pixel-8"])

    @field_validator("url")
    @classmethod
    def _youtube_only(cls, v: str) -> str:
        return validate_youtube_url(v)


class DownloadOut(BaseModel):
    id: str
    url: str
    device_id: str
    status: DownloadStatus
    title: str | None
    ext: str | None = None
    file_size: int | None
    error: str | None
    delivery_status: DeliveryStatus
    delivered_at: datetime | None
    backup_status: BackupStatus
    backup_attempts: int
    drive_file_id: str | None
    backup_error: str | None
    file_url: str | None
    thumbnail_url: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_domain(cls, d: Download) -> "DownloadOut":
        return cls(
            **d.model_dump(include=set(cls.model_fields) - {"file_url", "thumbnail_url"}),
            file_url=file_url_for(d.id) if d.status == DownloadStatus.READY else None,
            thumbnail_url=thumbnail_url_for(d.id) if d.thumbnail_path else None,
        )


class ReadyRequest(BaseModel):
    limit: int | None = Field(default=None, ge=1, le=100)


class PendingItem(BaseModel):
    download_id: str
    title: str | None
    file_size: int | None
    size: int | None = None
    file_url: str
    thumbnail_url: str | None
    file_ext: str
    source: str = "local"
    created_at: datetime


class ReadyResponse(BaseModel):
    device_id: str
    count: int
    items: list[PendingItem]


class RestoreRequest(BaseModel):
    have_ids: list[str] = Field(default_factory=list)


class RestoreState(BaseModel):
    state: str
    total: int
    total_bytes: int
    queued: int
    in_flight: int
    delivered: int
    failed: int
    skipped: int
