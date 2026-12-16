import logging
from pathlib import Path

from app.domain.models import BackupStatus, DeliveryStatus, DownloadStatus
from app.core.logging import setup_logging


async def _prepared(container):
    d = await container.download_service.create("https://youtu.be/abc", "phone-1")
    await container.download_service.process(d.id)
    return d


async def test_successful_upload(container, backup_processor, backup_service):
    d = await _prepared(container)
    raw = await container.backup_queue.reserve()
    await backup_processor.handle(raw)

    d = await container.repo.get(d.id)
    assert d.backup_status == BackupStatus.UPLOADED
    assert d.drive_file_id == "drive-file-1"
    assert d.backed_up_at is not None
    assert backup_service.calls[0][1].endswith("[" + d.id[:8] + "].mp3")
    assert (await container.backup_queue.sizes())["processing"] == 0


async def test_failure_schedules_retry_without_breaking_local_flow(container, backup_processor, backup_service):
    d = await _prepared(container)
    backup_service.fail = True
    raw = await container.backup_queue.reserve()
    await backup_processor.handle(raw)

    d = await container.repo.get(d.id)
    sizes = await container.backup_queue.sizes()
    assert sizes["delayed"] == 1 and sizes["processing"] == 0
    assert d.backup_status == BackupStatus.QUEUED
    assert d.backup_attempts == 1
    assert "drive no disponible" in d.backup_error
    # el flujo local sigue intacto
    assert d.status == DownloadStatus.READY
    assert d.delivery_status == DeliveryStatus.PENDING
    assert len(await container.delivery_service.fetch_pending("phone-1")) == 1


async def test_gives_up_after_max_attempts(container, backup_processor, backup_service):
    d = await _prepared(container)
    backup_service.fail = True
    raw = await container.backup_queue.reserve()
    await container.backup_queue.ack(raw)
    await container.backup_queue.enqueue({"download_id": d.id, "attempt": 2})  # último intento (max=3)
    await backup_processor.handle(await container.backup_queue.reserve())

    d = await container.repo.get(d.id)
    sizes = await container.backup_queue.sizes()
    assert d.backup_status == BackupStatus.FAILED
    assert sizes["dead"] == 1 and sizes["delayed"] == 0
    assert d.status == DownloadStatus.READY


async def test_already_uploaded_is_skipped(container, backup_processor, backup_service):
    d = await _prepared(container)
    await backup_processor.handle(await container.backup_queue.reserve())
    await container.backup_queue.enqueue({"download_id": d.id, "attempt": 0})
    await backup_processor.handle(await container.backup_queue.reserve())
    assert len(backup_service.calls) == 1


async def test_retry_then_success(container, backup_processor, backup_service):
    d = await _prepared(container)
    backup_service.fail = True
    await backup_processor.handle(await container.backup_queue.reserve())
    backup_service.fail = False
    await container.backup_queue.promote_due(now=10**12)  # fuerza que el reintento venza
    await backup_processor.handle(await container.backup_queue.reserve())

    d = await container.repo.get(d.id)
    assert d.backup_status == BackupStatus.UPLOADED
    assert d.backup_error is None


async def test_missing_local_file_fails_permanently(container, backup_processor):
    d = await _prepared(container)
    Path((await container.repo.get(d.id)).file_path).unlink()
    await backup_processor.handle(await container.backup_queue.reserve())

    d = await container.repo.get(d.id)
    assert d.backup_status == BackupStatus.FAILED
    assert (await container.backup_queue.sizes())["dead"] == 1


async def test_success_log_includes_download_id(container, backup_processor, caplog):
    d = await _prepared(container)
    caplog.set_level(logging.INFO, logger="backup_processor")

    await backup_processor.handle(await container.backup_queue.reserve())

    assert "backup start" in caplog.text
    assert "backup ok" in caplog.text
    assert d.id in caplog.text


async def test_retry_and_permanent_failure_logs(container, backup_processor, backup_service, caplog):
    d = await _prepared(container)
    backup_service.fail = True
    caplog.set_level(logging.INFO, logger="backup_processor")

    await backup_processor.handle(await container.backup_queue.reserve())

    assert "backup retry" in caplog.text
    assert d.id in caplog.text

    raw = await container.backup_queue.reserve()
    if raw:
        await container.backup_queue.ack(raw)
    await container.backup_queue.enqueue({"download_id": d.id, "attempt": 2})
    await backup_processor.handle(await container.backup_queue.reserve())

    assert "backup failed permanently" in caplog.text


def test_secret_values_are_redacted_from_caplog(monkeypatch, caplog):
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "TEST-CLIENT-SECRET")
    monkeypatch.setenv("GOOGLE_REFRESH_TOKEN", "TEST-REFRESH-TOKEN")
    setup_logging("INFO")
    caplog.set_level(logging.INFO)
    test_logger = logging.getLogger("backup_processor")

    test_logger.error(
        "unexpected secret=%s and secret=%s",
        "TEST-REFRESH-TOKEN",
        "TEST-CLIENT-SECRET",
    )
    try:
        raise RuntimeError("TEST-REFRESH-TOKEN TEST-CLIENT-SECRET")
    except RuntimeError:
        test_logger.exception("backup processing failed unexpectedly")

    assert "TEST-REFRESH-TOKEN" not in caplog.text
    assert "TEST-CLIENT-SECRET" not in caplog.text


def test_setup_logging_respects_level(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    setup_logging("DEBUG")
    assert logging.getLogger().level == logging.DEBUG
