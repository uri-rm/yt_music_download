from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi import Header, HTTPException
from pathlib import Path as FsPath

from app.api.deps import get_container, require_api_key
from app.container import Container
from app.core.errors import ConflictError, NotFoundError
from app.domain.models import BackupStatus, DownloadStatus
from app.schemas.downloads import DownloadCreate, DownloadOut
from pydantic import BaseModel
import httpx


class NackRequest(BaseModel):
    reason: str = "Descarga fallida"
from app.utils.files import safe_filename
from app.utils.validators import DEVICE_ID_PATTERN

router = APIRouter(prefix="/api/v1/downloads", tags=["downloads"], dependencies=[Depends(require_api_key)])


async def _get_or_404(container: Container, download_id: str):
    download = await container.repo.get(download_id)
    if download is None:
        raise NotFoundError("Descarga no encontrada")
    return download


@router.post("", response_model=DownloadOut, status_code=202)
async def create_download(
    body: DownloadCreate, background: BackgroundTasks, container: Container = Depends(get_container)
):
    """El teléfono envía la URL. Responde 202 y procesa en segundo plano."""
    download = await container.download_service.create(body.url, body.device_id)
    background.add_task(container.download_service.process, download.id)
    return DownloadOut.from_domain(download)


@router.get("", response_model=list[DownloadOut])
async def list_downloads(
    device_id: str | None = Query(default=None, pattern=DEVICE_ID_PATTERN),
    limit: int = Query(default=50, ge=1, le=200),
    container: Container = Depends(get_container),
):
    return [DownloadOut.from_domain(d) for d in await container.repo.list(device_id, limit)]


@router.get("/{download_id}", response_model=DownloadOut)
async def get_download(download_id: str = Path(...), container: Container = Depends(get_container)):
    return DownloadOut.from_domain(await _get_or_404(container, download_id))


@router.get("/{download_id}/file")
async def get_file(
    download_id: str,
    range: str | None = Header(default=None, alias="Range"),
    container: Container = Depends(get_container),
):
    download = await _get_or_404(container, download_id)
    if download.file_path and FsPath(download.file_path).is_file():
        suffix = FsPath(download.file_path).suffix.lower()
    else:
        ext = (download.ext or "").lower().lstrip(".")
        suffix = f".{ext}" if ext else ""

    if range:
        import re
        if not re.fullmatch(r"bytes=\d*-\d*(?:,\d*-\d*)*", range):
            raise HTTPException(status_code=416, detail="Range inválido")

    if download.file_path and FsPath(download.file_path).is_file():
        if download.status != DownloadStatus.READY:
            raise ConflictError(f"El archivo aún no está listo (estado: {download.status.value})")
        media_type = "audio/mpeg" if suffix == ".mp3" else "audio/mp4" if suffix == ".m4a" else "video/mp4"
        ext = suffix.lstrip(".") or "mp4"
        return FileResponse(
            download.file_path,
            media_type=media_type,
            filename=f"{safe_filename(download.title)}.{ext}",
        )

    if not container.settings.enable_drive_backup or container.drive is None:
        raise ConflictError("El archivo local no existe y el respaldo a Drive está desactivado")
    if not download.drive_file_id:
        raise HTTPException(status_code=404, detail="No hay archivo local ni copia en Google Drive")

    try:
        stream = await container.drive.stream_file(download.drive_file_id, range)
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status == 404:
            raise HTTPException(status_code=410, detail="El archivo fue borrado de Google Drive")
        if status in (403, 429):
            raise HTTPException(status_code=503, detail="Google Drive está limitando las solicitudes")
        raise

    if stream.status == 404:
        if stream.close:
            await stream.close()
        raise HTTPException(status_code=410, detail="El archivo fue borrado de Google Drive")
    if stream.status in (403, 429):
        retry_after = stream.headers.get("retry-after")
        if stream.close:
            await stream.close()
        headers = {"Retry-After": retry_after} if retry_after else None
        raise HTTPException(status_code=503, detail="Google Drive está limitando las solicitudes", headers=headers)
    if stream.status not in (200, 206):
        if stream.close:
            await stream.close()
        raise HTTPException(status_code=502, detail="Google Drive no pudo entregar el archivo")

    if suffix == ".mp3":
        media_type = "audio/mpeg"
    elif suffix == ".m4a":
        media_type = "audio/mp4"
    elif suffix == ".mp4":
        media_type = "video/mp4"
    else:
        media_type = "application/octet-stream"
    ext = suffix.lstrip(".") or "mp4"
    headers = {"Accept-Ranges": "bytes"}
    if stream.headers.get("content-length"):
        headers["Content-Length"] = stream.headers["content-length"]
    if stream.headers.get("content-range"):
        headers["Content-Range"] = stream.headers["content-range"]
    if stream.status == 206:
        headers["Accept-Ranges"] = "bytes"
    return StreamingResponse(
        stream.chunks,
        status_code=stream.status,
        media_type=media_type,
        headers={
            **headers,
            "Content-Disposition": f'attachment; filename="{safe_filename(download.title)}.{ext}"',
        },
        background=None,
    )


@router.get("/{download_id}/thumbnail")
async def get_thumbnail(download_id: str, container: Container = Depends(get_container)):
    download = await _get_or_404(container, download_id)
    if not download.thumbnail_path:
        raise NotFoundError("Miniatura no encontrada")
    if not FsPath(download.thumbnail_path).is_file():
        raise NotFoundError("Miniatura no encontrada")
    return FileResponse(download.thumbnail_path, media_type="image/jpeg")


@router.post("/{download_id}/ack", response_model=DownloadOut)
async def ack_delivery(download_id: str, container: Container = Depends(get_container)):
    """El teléfono confirma que recibió el archivo -> se marca DELIVERED y no se reenvía."""
    download = await _get_or_404(container, download_id)
    if container.restore_service:
        restored = await container.restore_service.acknowledge(download.device_id, download_id)
        if restored:
            return DownloadOut.from_domain(download)
    return DownloadOut.from_domain(await container.delivery_service.acknowledge(download_id))


@router.post("/{download_id}/nack", response_model=DownloadOut)
async def nack_restore(
    download_id: str,
    body: NackRequest,
    container: Container = Depends(get_container),
):
    download = await _get_or_404(container, download_id)
    if container.restore_service is None:
        raise ConflictError("La restauración no está disponible")
    handled = await container.restore_service.nack(download.device_id, download_id, body.reason)
    if not handled:
        raise ConflictError("El elemento no está reservado en una restauración")
    return DownloadOut.from_domain(download)


@router.post("/{download_id}/backup/retry", response_model=DownloadOut, status_code=202)
async def retry_backup(download_id: str, container: Container = Depends(get_container)):
    """Re-encola manualmente el respaldo a Drive (p. ej. si quedó FAILED)."""
    download = await _get_or_404(container, download_id)
    if not container.settings.enable_drive_backup:
        raise ConflictError("El respaldo a Google Drive está desactivado")
    if download.status != DownloadStatus.READY:
        raise ConflictError("El archivo aún no está listo")
    if download.backup_status == BackupStatus.UPLOADED:
        raise ConflictError("Ya está respaldado en Drive")
    return DownloadOut.from_domain(await container.download_service.requeue_backup(download_id))
