import json

from app.core.errors import NotFoundError
from app.domain.models import DeliveryStatus, Download, DownloadStatus, utcnow
from app.queues.base import serialize
from app.queues.delivery import DeliveryQueues
from app.repositories.downloads import DownloadRepository


class DeliveryService:
    """Cola 1. Modelo *pull*: el teléfono manda la señal 'ready' al reconectar y recibe
    los pendientes; confirma cada uno con 'ack'. Sin ack, el siguiente 'ready' lo reenvía."""

    def __init__(self, repo: DownloadRepository, queues: DeliveryQueues, batch_size: int = 20, cleaner=None):
        self.repo = repo
        self.queues = queues
        self.batch_size = batch_size
        self.cleaner = cleaner

    async def enqueue(self, download: Download) -> Download | None:
        await self.queues.for_device(download.device_id).enqueue({"download_id": download.id})
        return await self.repo.update(
            download.id, delivery_status=DeliveryStatus.PENDING, delivery_enqueued_at=utcnow()
        )

    async def fetch_pending(self, device_id: str, limit: int | None = None) -> list[Download]:
        queue = self.queues.for_device(device_id)
        # Lo que se entregó antes y nunca se confirmó vuelve a la cola.
        await queue.requeue_processing()

        limit = min(limit or self.batch_size, self.batch_size)
        items: list[Download] = []
        while len(items) < limit:
            raw = await queue.reserve()
            if raw is None:
                break
            download = await self.repo.get(json.loads(raw)["download_id"])
            if (
                download is None
                or download.status != DownloadStatus.READY
                or download.delivery_status == DeliveryStatus.DELIVERED
            ):
                await queue.ack(raw)  # descarta basura / ya entregados
                continue
            items.append(download)
        return items

    async def acknowledge(self, download_id: str) -> Download:
        download = await self.repo.get(download_id)
        if download is None:
            raise NotFoundError("Descarga no encontrada")
        await self.queues.for_device(download.device_id).ack(serialize({"download_id": download.id}))
        if download.delivery_status != DeliveryStatus.DELIVERED:
            download = await self.repo.update(
                download.id, delivery_status=DeliveryStatus.DELIVERED, delivered_at=utcnow()
            )
        if self.cleaner:
            self.cleaner.clean(download)
            await self.repo.update(download.id, file_path=download.file_path, thumbnail_path=download.thumbnail_path)
        return download
