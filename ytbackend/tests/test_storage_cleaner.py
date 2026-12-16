from pathlib import Path

from app.domain.models import BackupStatus, DeliveryStatus, Download
from app.services.storage_cleaner import StorageCleaner


def test_cleaner_removes_delivered_uploaded_and_disabled(tmp_path):
    storage = tmp_path / "storage"
    tmp = tmp_path / "tmp"
    storage.mkdir()
    tmp.mkdir()
    file_path = storage / "song.mp3"
    file_path.write_bytes(b"audio")

    cleaner = StorageCleaner(storage, tmp)
    download = Download(
        id="song",
        url="",
        device_id="phone-1",
        file_path=str(file_path),
        delivery_status=DeliveryStatus.DELIVERED,
        backup_status=BackupStatus.UPLOADED,
    )
    cleaner.clean(download)
    assert not file_path.exists()
    assert download.file_path is None

    disabled_path = storage / "disabled.mp3"
    disabled_path.write_bytes(b"audio")
    disabled = Download(
        id="disabled",
        url="",
        device_id="phone-1",
        file_path=str(disabled_path),
        delivery_status=DeliveryStatus.DELIVERED,
        backup_status=BackupStatus.DISABLED,
    )
    cleaner.clean(disabled)
    assert not disabled_path.exists()


def test_cleaner_keeps_failed_queued_and_updating(tmp_path):
    storage = tmp_path / "storage"
    storage.mkdir()

    cleaner = StorageCleaner(storage, tmp_path / "tmp")
    for backup_status in (BackupStatus.FAILED, BackupStatus.QUEUED, BackupStatus.UPLOADING):
        path = storage / f"{backup_status.value}.mp3"
        path.write_bytes(b"audio")
        download = Download(
            id=backup_status.value,
            url="",
            device_id="phone-1",
            file_path=str(path),
            delivery_status=DeliveryStatus.DELIVERED,
            backup_status=backup_status,
        )
        cleaner.clean(download)
        assert path.exists()


def test_sweeper_removes_parts_and_empty_dirs(tmp_path):
    storage = tmp_path / "storage"
    orphan = tmp_path / "tmp" / "old"
    orphan.mkdir(parents=True)
    (orphan / "fragment.part").write_bytes(b"part")
    (orphan / "keep.txt").write_text("keep")

    cleaner = StorageCleaner(storage, tmp_path / "tmp")
    cleaner.sweep()
    assert not (orphan / "fragment.part").exists()
