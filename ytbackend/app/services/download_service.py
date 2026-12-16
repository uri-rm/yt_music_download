import asyncio
import logging
import shutil
from pathlib import Path

from app.core.config import Settings
from app.domain.models import BackupStatus, Download, DownloadStatus, utcnow
from app.queues.base import ReliableQueue
from app.repositories.downloads import DownloadRepository
from app.services.delivery_service import DeliveryService
from app.services.downloader import MediaDownloader
from app.services.processor import MediaProcessor

log = logging.getLogger(__name__)


class DownloadService:
    """Orquesta: descargar por partes -> reconstruir -> (cola 1 + cola 2, de forma independiente)."""

    def __init__(
        self,
        repo: DownloadRepository,
        downloader: MediaDownloader,
        processor: MediaProcessor,
        delivery: DeliveryService,
        backup_queue: ReliableQueue,
        settings: Settings,
    ):
        self.repo = repo
        self.downloader = downloader
        self.processor = processor
        self.delivery = delivery
        self.backup_queue = backup_queue
        self.settings = settings
        self._sem = asyncio.Semaphore(settings.max_concurrent_downloads)

    async def create(self, url: str, device_id: str) -> Download:
        return await self.repo.add(Download(url=url, device_id=device_id))

    async def process(self, download_id: str) -> None:
        async with self._sem:
            download = await self.repo.get(download_id)
            if download is None or download.status == DownloadStatus.READY:
                return

            workdir = self.settings.tmp_dir / download.id
            try:
                await self.repo.update(download.id, status=DownloadStatus.DOWNLOADING, error=None)
                media = await self.downloader.download(download.url, workdir)

                await self.repo.update(
                    download.id, status=DownloadStatus.PROCESSING, title=media.title, video_id=media.video_id
                )
                self.settings.storage_dir.mkdir(parents=True, exist_ok=True)
                output = self.settings.storage_dir / f"{download.id}.mp3"
                thumbnail_path = await self._copy_thumbnail(download.id, media.thumbnail)
                await self.processor.to_mp3(
                    media.parts[0], output, title=media.title, thumbnail=thumbnail_path,
                )

                ready = await self.repo.update(
                    download.id,
                    status=DownloadStatus.READY,
                    ext="mp3",
                    file_path=str(output),
                    thumbnail_path=str(thumbnail_path) if thumbnail_path else None,
                    file_size=output.stat().st_size,
                )
            except Exception as exc:
                log.exception("Descarga %s falló", download_id)
                await self.repo.update(download_id, status=DownloadStatus.FAILED, error=str(exc)[:500])
                return
            finally:
                shutil.rmtree(workdir, ignore_errors=True)

        # Fuera del semáforo. Cada encolado es independiente: si uno falla, el otro sigue.
        await self._enqueue_delivery(ready)
        await self._enqueue_backup(ready)

    async def _enqueue_delivery(self, download: Download) -> None:
        try:
            await self.delivery.enqueue(download)
        except Exception:
            log.exception("No se pudo encolar la entrega de %s", download.id)

    async def _enqueue_backup(self, download: Download) -> None:
        try:
            if not self.settings.enable_drive_backup:
                await self.repo.update(download.id, backup_status=BackupStatus.DISABLED)
                return
            await self.backup_queue.enqueue({"download_id": download.id, "attempt": 0})
            await self.repo.update(download.id, backup_status=BackupStatus.QUEUED, backup_queued_at=utcnow())
        except Exception:
            log.exception("No se pudo encolar el respaldo de %s", download.id)

    async def _copy_thumbnail(self, download_id: str, source: Path | None):
        if source is None:
            return None
        target = self.settings.storage_dir / f"{download_id}.jpg"
        try:
            proc = await asyncio.create_subprocess_exec(
                self.settings.ffmpeg_path,
                "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(source),
                "-vf", "scale='min(720,iw)':-2",
                "-frames:v", "1",
                "-q:v", "2",
                str(target),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await proc.communicate()
            if proc.returncode == 0 and target.exists():
                return target
        except Exception:
            log.warning("No se pudo preparar la miniatura de %s", download_id, exc_info=True)
        try:
            shutil.copy2(source, target)
            return target
        except Exception:
            log.warning("No se pudo copiar la miniatura de %s", download_id, exc_info=True)
        return None

    async def requeue_backup(self, download_id: str) -> Download | None:
        """Re-encola manualmente un respaldo (p. ej. tras FAILED)."""
        await self.backup_queue.enqueue({"download_id": download_id, "attempt": 0})
        return await self.repo.update(
            download_id, backup_status=BackupStatus.QUEUED, backup_error=None, backup_queued_at=utcnow()
        )

    async def incomplete_ids(self) -> list[str]:
        return [d.id for d in await self.repo.list_incomplete()]
