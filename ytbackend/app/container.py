from dataclasses import dataclass, field
from typing import Awaitable, Callable

from redis.asyncio import Redis

from app.core.config import Settings
from app.db import init_db
from app.queues.base import ReliableQueue
from app.queues.backup import make_backup_queue
from app.queues.delivery import DeliveryQueues
from app.repositories.downloads import BeanieDownloadRepository, DownloadRepository
from app.services.delivery_service import DeliveryService
from app.services.download_service import DownloadService
from app.services.downloader import YtDlpDownloader
from app.services.processor import FfmpegProcessor
from app.backup.drive import GoogleDriveBackupService
from app.services.restore_service import RestoreService
from app.services.storage_cleaner import StorageCleaner


@dataclass
class Container:
    settings: Settings
    redis: Redis
    repo: DownloadRepository
    delivery_queues: DeliveryQueues
    backup_queue: ReliableQueue
    delivery_service: DeliveryService
    download_service: DownloadService
    closers: list[Callable[[], Awaitable[None]]] = field(default_factory=list)
    drive: object | None = None
    restore_service: object | None = None
    storage_cleaner: StorageCleaner | None = None

    async def close(self) -> None:
        for closer in self.closers:
            await closer()


async def build_container(settings: Settings) -> Container:
    client = await init_db(settings)
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    repo = BeanieDownloadRepository()
    drive = None
    if settings.enable_drive_backup:
        drive = GoogleDriveBackupService(
            settings.google_client_id or "",
            settings.google_client_secret or "",
            settings.google_refresh_token or "",
            settings.google_drive_folder_id or "",
            stream_chunk_kb=settings.drive_stream_chunk_kb,
            max_streams=settings.max_drive_streams,
        )
    delivery_queues = DeliveryQueues(redis)
    backup_queue = make_backup_queue(redis)
    storage_cleaner = StorageCleaner(settings.storage_dir, settings.tmp_dir)
    storage_cleaner.sweep()
    delivery_service = DeliveryService(
        repo, delivery_queues, settings.delivery_batch_size, storage_cleaner
    )
    download_service = DownloadService(
        repo, YtDlpDownloader(settings), FfmpegProcessor(
            settings.ffmpeg_path, settings.audio_bitrate_kbps
        ),
        delivery_service, backup_queue, settings,
    )
    restore_service = RestoreService(
        redis, repo, drive, settings.restore_batch_size, settings.restore_max_attempts
    ) if drive else None

    async def close_redis() -> None:
        await redis.aclose()

    async def close_mongo() -> None:
        client.close()

    return Container(
        settings, redis, repo, delivery_queues, backup_queue,
        delivery_service, download_service, closers=[close_redis, close_mongo],
        drive=drive, restore_service=restore_service, storage_cleaner=storage_cleaner,
    )
