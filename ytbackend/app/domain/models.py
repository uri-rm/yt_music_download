from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DownloadStatus(str, Enum):
    PENDING = "PENDING"
    DOWNLOADING = "DOWNLOADING"
    PROCESSING = "PROCESSING"
    READY = "READY"
    FAILED = "FAILED"


class DeliveryStatus(str, Enum):
    NOT_READY = "NOT_READY"   # el archivo aún no existe
    PENDING = "PENDING"       # en la cola de entrega al teléfono
    DELIVERED = "DELIVERED"   # el teléfono confirmó (ack)


class BackupStatus(str, Enum):
    DISABLED = "DISABLED"
    NOT_QUEUED = "NOT_QUEUED"
    QUEUED = "QUEUED"         # en cola (o esperando reintento)
    UPLOADING = "UPLOADING"
    UPLOADED = "UPLOADED"
    FAILED = "FAILED"         # agotó reintentos


class DownloadFields(BaseModel):
    """Campos persistidos; compartidos entre la entidad de dominio y el documento Beanie."""

    model_config = ConfigDict(extra="ignore")

    url: str
    device_id: str

    status: DownloadStatus = DownloadStatus.PENDING
    title: str | None = None
    ext: str | None = None
    video_id: str | None = None
    file_path: str | None = None
    thumbnail_path: str | None = None
    file_size: int | None = None
    error: str | None = None

    delivery_status: DeliveryStatus = DeliveryStatus.NOT_READY
    delivery_enqueued_at: datetime | None = None
    delivered_at: datetime | None = None

    backup_status: BackupStatus = BackupStatus.NOT_QUEUED
    backup_attempts: int = 0
    backup_queued_at: datetime | None = None
    backed_up_at: datetime | None = None
    drive_file_id: str | None = None
    backup_error: str | None = None

    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class Download(DownloadFields):
    id: str = Field(default_factory=lambda: uuid4().hex)
