from pathlib import Path

from app.domain.models import BackupStatus, DeliveryStatus, DownloadStatus
from app.services.download_service import DownloadService
from app.services.delivery_service import DeliveryService
from tests.fakes import FakeProcessor


async def test_success_fills_both_queues(container):
    svc = container.download_service
    d = await svc.create("https://youtu.be/abc", "phone-1")
    await svc.process(d.id)

    d = await container.repo.get(d.id)
    assert d.status == DownloadStatus.READY
    assert d.title == "Test Video"
    assert d.file_path.endswith(".mp3")
    assert Path(d.file_path).read_bytes() == b"FAKE_MP3"
    assert d.thumbnail_path.endswith(".jpg")
    assert Path(d.thumbnail_path).read_bytes() == b"JPEG"
    assert d.delivery_status == DeliveryStatus.PENDING
    assert d.backup_status == BackupStatus.QUEUED

    assert (await container.delivery_queues.for_device("phone-1").sizes())["pending"] == 1
    assert (await container.backup_queue.sizes())["pending"] == 1


async def test_temp_dir_is_cleaned(container, settings):
    d = await container.download_service.create("https://youtu.be/abc", "phone-1")
    await container.download_service.process(d.id)
    assert not (settings.tmp_dir / d.id).exists()


async def test_download_failure_marks_failed_and_enqueues_nothing(container, downloader):
    downloader.fail = True
    d = await container.download_service.create("https://youtu.be/abc", "phone-1")
    await container.download_service.process(d.id)

    d = await container.repo.get(d.id)
    assert d.status == DownloadStatus.FAILED
    assert "boom" in d.error
    assert (await container.delivery_queues.for_device("phone-1").sizes())["pending"] == 0
    assert (await container.backup_queue.sizes())["pending"] == 0


async def test_backup_disabled_does_not_enqueue(container, settings, downloader):
    disabled = settings.model_copy(update={"enable_drive_backup": False})
    svc = DownloadService(
        container.repo, downloader, FakeProcessor(), container.delivery_service,
        container.backup_queue, disabled,
    )
    d = await svc.create("https://youtu.be/abc", "phone-1")
    await svc.process(d.id)

    d = await container.repo.get(d.id)
    assert d.backup_status == BackupStatus.DISABLED
    assert (await container.backup_queue.sizes())["pending"] == 0
    assert d.delivery_status == DeliveryStatus.PENDING


async def test_thumbnail_failure_keeps_download_ready(container, downloader):
    downloader.fail_thumbnail = True
    d = await container.download_service.create("https://youtu.be/abc", "phone-1")
    await container.download_service.process(d.id)

    d = await container.repo.get(d.id)
    assert d.status == DownloadStatus.READY
    assert d.thumbnail_path is None


async def test_delivery_enqueue_failure_does_not_block_backup(container, monkeypatch):
    async def boom(*args, **kwargs):
        raise RuntimeError("redis caído")

    monkeypatch.setattr(container.delivery_service, "enqueue", boom)
    d = await container.download_service.create("https://youtu.be/abc", "phone-1")
    await container.download_service.process(d.id)

    d = await container.repo.get(d.id)
    assert d.status == DownloadStatus.READY
    assert d.backup_status == BackupStatus.QUEUED
    assert (await container.backup_queue.sizes())["pending"] == 1
