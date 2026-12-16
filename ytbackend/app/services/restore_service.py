import json
import time
from pathlib import Path

from app.backup.drive import BackupService
from app.domain.models import BackupStatus, DeliveryStatus, Download, DownloadStatus
from app.queues.base import ReliableQueue, serialize
from app.repositories.downloads import DownloadRepository


class RestoreService:
    def __init__(
        self,
        redis,
        repo: DownloadRepository,
        drive: BackupService,
        batch_size: int = 5,
        max_attempts: int = 3,
    ):
        self.redis = redis
        self.repo = repo
        self.drive = drive
        self.batch_size = batch_size
        self.max_attempts = max_attempts

    def _queue(self, device_id: str) -> ReliableQueue:
        return ReliableQueue(self.redis, f"ytdl:restore:{device_id}")

    def _state_key(self, device_id: str) -> str:
        return f"ytdl:restore:{device_id}:state"

    async def get_state(self, device_id: str) -> dict:
        raw = await self.redis.hgetall(self._state_key(device_id))
        return {
            "state": raw.get("state", "idle"),
            "total": int(raw.get("total", 0)),
            "total_bytes": int(raw.get("total_bytes", 0)),
            "queued": int(raw.get("queued", 0)),
            "in_flight": int(raw.get("in_flight", 0)),
            "delivered": int(raw.get("delivered", 0)),
            "failed": int(raw.get("failed", 0)),
            "skipped": int(raw.get("skipped", 0)),
        }

    async def cancel(self, device_id: str) -> dict:
        queue = self._queue(device_id)
        await queue.redis.delete(queue.pending_key, queue.delayed_key)
        await queue.requeue_processing()
        await queue.redis.delete(queue.pending_key)
        await queue.redis.delete(queue.processing_key)
        await self.redis.hset(self._state_key(device_id), mapping={"state": "cancelled"})
        await self.redis.expire(self._state_key(device_id), 24 * 3600)
        return await self.get_state(device_id)

    async def start(self, device_id: str, have_ids: list[str]) -> dict:
        existing = await self.get_state(device_id)
        if existing["state"] == "active":
            return existing

        files = await self.drive.list_files()
        known = await self.repo.list(limit=1000)
        by_drive_id = {d.drive_file_id: d for d in known if d.drive_file_id}

        queued = 0
        total_bytes = 0
        skipped = 0
        queue = self._queue(device_id)
        await queue.redis.delete(queue.pending_key, queue.processing_key, queue.delayed_key, queue.dead_key)

        have_set = set(have_ids)
        for item in files:
            suffix = Path(item.name).suffix.lower()
            ext = suffix.lstrip(".") or "mp4"
            id_match = None
            name_root = Path(item.name).stem
            import re
            match = re.search(r"\s*\[([A-Za-z0-9_-]{8})\]\s*$", name_root)
            if match:
                id_match = match.group(1)

            if id_match and any(h.startswith(id_match) for h in have_ids):
                skipped += 1
                continue

            download = by_drive_id.get(item.id)
            if download is not None:
                if download.id in have_set:
                    skipped += 1
                    continue
                if download.device_id != device_id:
                    download = await self.repo.update(download.id, device_id=device_id)
                download_id = download.id
                title = download.title or name_root
                ext = download.ext or ext
            else:
                title = re.sub(r"\s*\[[A-Za-z0-9_-]{8}\]\s*$", "", name_root).strip() or name_root
                download_id = id_match + self._random_suffix(24) if id_match else self._random_id()
                download = Download(
                    id=download_id,
                    url="",
                    device_id=device_id,
                    title=title,
                    ext=ext,
                    status=DownloadStatus.READY,
                    backup_status=BackupStatus.UPLOADED,
                    drive_file_id=item.id,
                )
                download = await self.repo.add(download)

            total_bytes += item.size
            await queue.enqueue({
                "download_id": download_id,
                "drive_file_id": item.id,
                "name": item.name,
                "size": item.size,
                "ext": ext,
                "attempt": 0,
            })
            queued += 1

        state = {
            "state": "active" if queued else "done",
            "total": queued + skipped,
            "total_bytes": total_bytes,
            "queued": queued,
            "in_flight": 0,
            "delivered": 0,
            "failed": 0,
            "skipped": skipped,
        }
        await self.redis.hset(self._state_key(device_id), mapping={k: str(v) for k, v in state.items()})
        if queued:
            await self.redis.expire(self._state_key(device_id), 24 * 3600)
        else:
            await self.redis.expire(self._state_key(device_id), 24 * 3600)
        return await self.get_state(device_id)

    @staticmethod
    def _random_id() -> str:
        from uuid import uuid4
        return uuid4().hex

    @staticmethod
    def _random_suffix(length: int) -> str:
        import secrets
        return secrets.token_hex((length + 1) // 2)[:length]

    async def fetch_window(self, device_id: str) -> list[dict]:
        state = await self.get_state(device_id)
        if state["state"] != "active":
            return []
        queue = self._queue(device_id)
        await queue.promote_due()
        await queue.requeue_processing()
        items = []
        processing = await self.redis.llen(queue.processing_key)
        while processing < self.batch_size:
            raw = await queue.reserve()
            if raw is None:
                break
            payload = json.loads(raw)
            payload["attempt"] = int(payload.get("attempt", 0))
            items.append(payload)
            processing += 1
        await self._update_inflight(device_id, processing)
        if not items:
            if processing == 0:
                await self.redis.hset(self._state_key(device_id), mapping={"state": "done"})
        return items

    async def acknowledge(self, device_id: str, download_id: str) -> bool:
        queue = self._queue(device_id)
        found = None
        for raw in await self.redis.lrange(queue.processing_key, 0, -1):
            payload = json.loads(raw)
            if payload["download_id"] == download_id:
                found = raw
                break
        if found is None:
            return False
        await queue.ack(found)
        state = await self.get_state(device_id)
        await self.redis.hincrby(self._state_key(device_id), "delivered", 1)
        processing = await self.redis.llen(queue.processing_key)
        await self.redis.hset(
            self._state_key(device_id),
            mapping={"in_flight": str(processing), "queued": str(await self.redis.llen(queue.pending_key))},
        )
        pending = await self.redis.llen(queue.pending_key)
        delayed = await self.redis.zcard(queue.delayed_key)
        if processing == 0 and pending == 0 and delayed == 0:
            await self.redis.hset(self._state_key(device_id), mapping={"state": "done"})
        return True

    async def nack(self, device_id: str, download_id: str, reason: str) -> bool:
        queue = self._queue(device_id)
        found = None
        payload = None
        for raw in await self.redis.lrange(queue.processing_key, 0, -1):
            candidate = json.loads(raw)
            if candidate["download_id"] == download_id:
                found = raw
                payload = candidate
                break
        if found is None:
            return False
        attempt = int(payload.get("attempt", 0)) + 1
        if attempt < self.max_attempts:
            payload["attempt"] = attempt
            payload["error"] = reason[:500]
            await queue.retry(found, payload, delay=5 * attempt)
        else:
            await queue.dead(found, payload)
            await self.redis.hincrby(self._state_key(device_id), "failed", 1)
        processing = await self.redis.llen(queue.processing_key)
        await self.redis.hset(
            self._state_key(device_id),
            mapping={"in_flight": str(processing), "queued": str(await self.redis.llen(queue.pending_key))},
        )
        return True

    async def _update_inflight(self, device_id: str, processing: int) -> None:
        queue = self._queue(device_id)
        await self.redis.hset(
            self._state_key(device_id),
            mapping={
                "in_flight": str(processing),
                "queued": str(await self.redis.llen(queue.pending_key)),
            },
        )
