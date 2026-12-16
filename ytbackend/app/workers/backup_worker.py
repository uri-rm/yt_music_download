"""Worker de la cola 2: sube a Google Drive. Ejecutar con: python -m app.workers.backup_worker"""
import asyncio
import logging
import signal
import sys
import time

from redis.asyncio import Redis

from app.backup.drive import GoogleDriveBackupService
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db import init_db
from app.queues.backup import BACKUP_QUEUE_NAME, make_backup_queue
from app.repositories.downloads import BeanieDownloadRepository
from app.services.backup_service import BackupProcessor
from app.services.storage_cleaner import StorageCleaner

log = logging.getLogger("backup_worker")


async def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    log.info(
        "backup worker start: enable_drive_backup=%s google_drive_folder_id=%s "
        "backup_max_attempts=%s backup_retry_base_seconds=%s queue=%s python=%s "
        "google_client_id_present=%s google_client_secret_present=%s "
        "google_refresh_token_present=%s",
        settings.enable_drive_backup,
        settings.google_drive_folder_id or "",
        settings.backup_max_attempts,
        settings.backup_retry_base_seconds,
        BACKUP_QUEUE_NAME,
        sys.version.split()[0],
        bool(settings.google_client_id),
        bool(settings.google_client_secret),
        bool(settings.google_refresh_token),
    )

    if not settings.enable_drive_backup:
        log.info("ENABLE_DRIVE_BACKUP=false: el worker queda inactivo")
        await stop.wait()
        return

    missing = [
        n for n in ("google_client_id", "google_client_secret", "google_refresh_token", "google_drive_folder_id")
        if not getattr(settings, n)
    ]
    if missing:
        raise SystemExit(f"Faltan variables de Google Drive: {', '.join(missing)}")

    client = await init_db(settings)
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    queue = make_backup_queue(redis)
    cleaner = StorageCleaner(settings.storage_dir, settings.tmp_dir)
    cleaner.sweep()
    processor = BackupProcessor(
        BeanieDownloadRepository(),
        queue,
        GoogleDriveBackupService(
            settings.google_client_id,
            settings.google_client_secret,
            settings.google_refresh_token,
            settings.google_drive_folder_id,
        ),
        max_attempts=settings.backup_max_attempts,
        retry_base_seconds=settings.backup_retry_base_seconds,
        cleaner=cleaner,
    )

    # Un solo worker: lo que quedó "en proceso" por un crash vuelve a la cola.
    recovered = await queue.requeue_processing()
    log.info("backup recovery: recovered=%s processing_items", recovered)

    consecutive_errors = 0
    last_heartbeat = time.monotonic()
    while not stop.is_set():
        try:
            await queue.promote_due()
            raw = await queue.reserve(timeout=5)
            if raw:
                await processor.handle(raw)
            consecutive_errors = 0
            if time.monotonic() - last_heartbeat >= 60:
                sizes = await queue.sizes()
                log.info(
                    "backup heartbeat: pending=%s processing=%s delayed=%s dead=%s",
                    sizes["pending"],
                    sizes["processing"],
                    sizes["delayed"],
                    sizes["dead"],
                )
                last_heartbeat = time.monotonic()
        except Exception:
            consecutive_errors += 1
            log.exception(
                "backup worker iteration failed: consecutive_errors=%s",
                consecutive_errors,
            )
            await asyncio.sleep(2)

    log.info("backup worker shutdown: ordered shutdown")
    await redis.aclose()
    client.close()


if __name__ == "__main__":
    asyncio.run(main())
