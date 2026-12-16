from __future__ import annotations

from enum import Enum
from typing import Any, Protocol

from app.domain.models import Download, DownloadStatus, utcnow
from app.repositories.documents import DownloadDocument

INCOMPLETE = [DownloadStatus.PENDING, DownloadStatus.DOWNLOADING, DownloadStatus.PROCESSING]


class DownloadRepository(Protocol):
    async def add(self, download: Download) -> Download: ...
    async def get(self, download_id: str) -> Download | None: ...
    async def update(self, download_id: str, *, inc: dict[str, int] | None = None, **fields: Any) -> Download | None: ...
    async def list(self, device_id: str | None = None, limit: int = 50) -> list[Download]: ...
    async def list_incomplete(self) -> list[Download]: ...


def _clean(fields: dict[str, Any]) -> dict[str, Any]:
    return {k: (v.value if isinstance(v, Enum) else v) for k, v in fields.items()}


def _to_domain(doc: DownloadDocument) -> Download:
    data = doc.model_dump(exclude={"id", "revision_id", "download_id"})
    return Download(id=doc.download_id, **data)


class BeanieDownloadRepository:
    """Implementación sobre MongoDB con Beanie. Los updates son $set parciales
    para que la API y el worker de respaldo no se pisen entre sí."""

    async def add(self, download: Download) -> Download:
        doc = DownloadDocument(download_id=download.id, **download.model_dump(exclude={"id"}))
        await doc.insert()
        return download

    async def get(self, download_id: str) -> Download | None:
        doc = await DownloadDocument.find_one(DownloadDocument.download_id == download_id)
        return _to_domain(doc) if doc else None

    async def update(self, download_id: str, *, inc: dict[str, int] | None = None, **fields: Any) -> Download | None:
        fields["updated_at"] = utcnow()
        ops: dict[str, Any] = {"$set": _clean(fields)}
        if inc:
            ops["$inc"] = inc
        await DownloadDocument.find_one(DownloadDocument.download_id == download_id).update(ops)
        return await self.get(download_id)

    async def list(self, device_id: str | None = None, limit: int = 50) -> list[Download]:
        query = DownloadDocument.find({"device_id": device_id}) if device_id else DownloadDocument.find_all()
        docs = await query.sort("-created_at").limit(limit).to_list()
        return [_to_domain(d) for d in docs]

    async def list_incomplete(self) -> list[Download]:
        docs = await DownloadDocument.find({"status": {"$in": [s.value for s in INCOMPLETE]}}).to_list()
        return [_to_domain(d) for d in docs]
