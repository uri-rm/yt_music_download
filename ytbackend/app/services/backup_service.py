import json
import logging
import time
from pathlib import Path

from app.backup.drive import BackupService
from app.domain.models import BackupStatus, Download, utcnow
from app.queues.base import ReliableQueue
from app.repositories.downloads import DownloadRepository
from app.utils.files import safe_filename

log = logging.getLogger("backup_processor")


class BackupProcessor:
    """Consume un elemento de la cola de respaldo. No toca la entrega al teléfono:
    un fallo aquí nunca rompe el flujo local."""

    def __init__(
        self,
        repo: DownloadRepository,
        queue: ReliableQueue,
        backup: BackupService,
        max_attempts: int = 5,
        retry_base_seconds: int = 30,
        cleaner=None,
    ):
        self.repo = repo
        self.queue = queue
        self.backup = backup
        self.max_attempts = max_attempts
        self.retry_base_seconds = retry_base_seconds
        self.cleaner = cleaner

    async def handle(self, raw: str) -> None:
        try:
            payload = json.loads(raw)
            download_id = payload["download_id"]
        except Exception:
            log.exception("backup processing failed unexpectedly: download_id=unknown motivo=json payload invalido")
            raise

        attempt = int(payload.get("attempt", 0))

        try:
            download = await self.repo.get(download_id)
        except Exception as exc:
            log.exception(
                "backup processing failed unexpectedly: download_id=%s motivo=%s",
                download_id,
                exc,
            )
            raise

        if download is None:
            log.info("backup skipped: download_id=%s motivo=record_not_found", download_id)
            await self.queue.ack(raw)  # idempotente: nada que hacer
            return
        if download.backup_status == BackupStatus.UPLOADED and download.drive_file_id:
            log.info(
                "backup skipped already uploaded: download_id=%s drive_file_id=%s",
                download_id,
                download.drive_file_id,
            )
            await self.queue.ack(raw)  # idempotente: nada que hacer
            return

        path = Path(download.file_path) if download.file_path else None
        if path is None or not path.exists():
            log.error(
                "backup failed permanently: download_id=%s intentos=%s motivo=El archivo local no existe",
                download_id,
                attempt + 1,
            )
            await self._give_up(
                raw,
                payload,
                download,
                "El archivo local no existe",
                attempt=attempt,
            )
            return

        try:
            await self.repo.update(download_id, backup_status=BackupStatus.UPLOADING)
        except Exception as exc:
            log.exception(
                "backup processing failed unexpectedly: download_id=%s motivo=%s",
                download_id,
                exc,
            )
            raise

        try:
            size_bytes = path.stat().st_size
        except Exception as exc:
            log.exception(
                "backup processing failed unexpectedly: download_id=%s motivo=%s",
                download_id,
                exc,
            )
            raise
        try:
            suffix = path.suffix.lower().lstrip(".") or "mp4"
            name = f"{safe_filename(download.title)} [{download.id[:8]}].{suffix}"
            log.info(
                "backup start: download_id=%s intento=%s/%s file=%s bytes=%s",
                download_id,
                attempt + 1,
                self.max_attempts,
                name,
                size_bytes,
            )
            started = time.monotonic()
            file_id = await self.backup.upload(path, name)
        except Exception as exc:
            await self._on_failure(raw, payload, download, attempt, str(exc))
            return
        duration = max(time.monotonic() - started, 0.001)
        speed_mbps = (size_bytes / (1024 * 1024)) / duration
        log.info(
            "backup ok: download_id=%s drive_file_id=%s bytes=%s duration_seconds=%.3f speed_mbps=%.3f",
            download_id,
            file_id,
            size_bytes,
            duration,
            speed_mbps,
        )

        try:
            await self.repo.update(
                download_id,
                backup_status=BackupStatus.UPLOADED,
                drive_file_id=file_id,
                backed_up_at=utcnow(),
                backup_error=None,
            )
        except Exception as exc:
            log.exception(
                "backup processing failed unexpectedly: download_id=%s motivo=%s",
                download_id,
                exc,
            )
            raise
        uploaded = await self.repo.get(download_id)
        if uploaded and self.cleaner:
            self.cleaner.clean(uploaded)
            await self.repo.update(
                download_id,
                file_path=uploaded.file_path,
                thumbnail_path=uploaded.thumbnail_path,
            )
        await self.queue.ack(raw)

    async def _on_failure(self, raw: str, payload: dict, download: Download, attempt: int, error: str) -> None:
        next_attempt = attempt + 1
        try:
            await self.repo.update(
                download.id, inc={"backup_attempts": 1}, backup_error=error[:500]
            )
        except Exception as exc:
            log.exception(
                "backup processing failed unexpectedly: download_id=%s motivo=%s",
                download.id,
                exc,
            )
            raise
        if next_attempt >= self.max_attempts:
            log.error(
                "backup failed permanently: download_id=%s intentos=%s motivo=%s",
                download.id,
                next_attempt,
                error,
            )
            await self._give_up(raw, payload, download, error, attempt=attempt)
            return
        delay = self.retry_base_seconds * (2 ** attempt)
        log.warning(
            "backup retry: download_id=%s intento=%s/%s motivo=%s wait_seconds=%.3f",
            download.id,
            next_attempt,
            self.max_attempts,
            error,
            delay,
        )
        try:
            await self.repo.update(download.id, backup_status=BackupStatus.QUEUED)
            await self.queue.retry(raw, {**payload, "attempt": next_attempt}, delay=delay)
        except Exception as exc:
            log.exception(
                "backup processing failed unexpectedly: download_id=%s motivo=%s",
                download.id,
                exc,
            )
            raise

    async def _give_up(
        self,
        raw: str,
        payload: dict,
        download: Download,
        error: str,
        attempt: int = 0,
    ) -> None:
        try:
            await self.repo.update(download.id, backup_status=BackupStatus.FAILED, backup_error=error[:500])
            await self.queue.dead(raw, payload)
        except Exception as exc:
            log.exception(
                "backup processing failed unexpectedly: download_id=%s motivo=%s",
                download.id,
                exc,
            )
            raise
