from fastapi import APIRouter, Depends, Path, Body, Response

from app.api.deps import get_container, require_api_key
from app.container import Container
from app.schemas.downloads import (
    PendingItem,
    ReadyRequest,
    ReadyResponse,
    RestoreRequest,
    RestoreState,
    file_ext_for,
    file_url_for,
    thumbnail_url_for,
)
from app.utils.validators import DEVICE_ID_PATTERN
from app.domain.models import utcnow
from app.core.errors import ConflictError
import re
from pathlib import Path as FsPath

router = APIRouter(prefix="/api/v1/devices", tags=["devices"], dependencies=[Depends(require_api_key)])


@router.post("/{device_id}/ready", response_model=ReadyResponse)
async def device_ready(
    device_id: str = Path(..., pattern=DEVICE_ID_PATTERN),
    body: ReadyRequest | None = None,
    container: Container = Depends(get_container),
):
    """Señal de reconexión: el teléfono dice 'estoy listo para recibir pendientes'.
    Devuelve los elementos de su cola; luego debe descargar cada `file_url` y
    confirmar con POST /downloads/{id}/ack."""
    downloads = await container.delivery_service.fetch_pending(device_id, body.limit if body else None)
    items = [
        PendingItem(
            download_id=d.id, title=d.title, file_size=d.file_size,
            file_url=file_url_for(d.id), created_at=d.created_at,
            thumbnail_url=thumbnail_url_for(d.id) if d.thumbnail_path else None,
            file_ext=file_ext_for(d),
            size=d.file_size,
            source="local",
        )
        for d in downloads
    ]
    if container.restore_service:
        restore_items = await container.restore_service.fetch_window(device_id)
        for payload in restore_items:
            name_root = FsPath(payload["name"]).stem
            title = re.sub(r"\s*\[[A-Za-z0-9_-]{8}\]\s*$", "", name_root).strip() or name_root
            items.append(PendingItem(
                download_id=payload["download_id"],
                title=title,
                file_size=int(payload["size"]) if payload["size"] else None,
                size=int(payload["size"]) if payload["size"] else None,
                file_url=file_url_for(payload["download_id"]),
                thumbnail_url=None,
                file_ext=payload["ext"],
                source="drive",
                created_at=utcnow(),
            ))
    return ReadyResponse(device_id=device_id, count=len(items), items=items)


@router.post("/{device_id}/restore", response_model=RestoreState)
async def start_restore(
    device_id: str = Path(..., pattern=DEVICE_ID_PATTERN),
    body: RestoreRequest | None = None,
    container: Container = Depends(get_container),
    response: Response = None,
):
    if not container.settings.enable_drive_backup or container.restore_service is None:
        raise ConflictError("El respaldo a Google Drive está desactivado")
    state = await container.restore_service.start(
        device_id, body.have_ids if body else []
    )
    response.status_code = 200 if state["state"] == "active" else 202
    return RestoreState(**state)


@router.get("/{device_id}/restore", response_model=RestoreState)
async def get_restore(
    device_id: str = Path(..., pattern=DEVICE_ID_PATTERN),
    container: Container = Depends(get_container),
):
    if container.restore_service is None:
        raise ConflictError("El respaldo a Google Drive está desactivado")
    return RestoreState(**await container.restore_service.get_state(device_id))


@router.delete("/{device_id}/restore", response_model=RestoreState)
async def cancel_restore(
    device_id: str = Path(..., pattern=DEVICE_ID_PATTERN),
    container: Container = Depends(get_container),
):
    if container.restore_service is None:
        raise ConflictError("El respaldo a Google Drive está desactivado")
    return RestoreState(**await container.restore_service.cancel(device_id))
