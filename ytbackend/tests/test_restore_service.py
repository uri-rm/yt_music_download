from app.backup.drive import DriveFile
from app.domain.models import Download, DownloadStatus, BackupStatus
from app.services.restore_service import RestoreService


class FakeDrive:
    def __init__(self, count=12):
        self.files = [
            DriveFile(
                id=f"drive-{index}",
                name=f"song-{index} [abcdef12].mp3",
                size=100 + index,
                mimeType="audio/mpeg",
            )
            for index in range(count)
        ]

    async def list_files(self):
        return self.files


async def test_restore_window_and_have_ids(container, redis, repo):
    restore = RestoreService(redis, repo, FakeDrive(), batch_size=5, max_attempts=3)
    state = await restore.start("phone-1", [])
    assert state["state"] == "active"
    assert state["total"] == 12
    assert state["skipped"] == 0

    window = await restore.fetch_window("phone-1")
    assert len(window) == 5
    for item in window:
        await restore.acknowledge("phone-1", item["download_id"])
    window = await restore.fetch_window("phone-1")
    assert len(window) == 5

    repeated = await restore.start("phone-1", [])
    assert repeated["state"] == "active"


async def test_restore_cancel(container, redis, repo):
    restore = RestoreService(redis, repo, FakeDrive(), batch_size=5)
    await restore.start("phone-2", [])
    state = await restore.cancel("phone-2")
    assert state["state"] == "cancelled"


async def test_existing_record_changes_device_and_ack_finishes_window(redis, repo):
    drive = FakeDrive(count=1)
    existing = await repo.add(Download(
        id="abcdef12existing",
        url="",
        device_id="phone-old",
        title="Existing",
        ext="mp3",
        status=DownloadStatus.READY,
        backup_status=BackupStatus.UPLOADED,
        drive_file_id="drive-0",
    ))

    restore = RestoreService(redis, repo, drive, batch_size=5, max_attempts=3)
    state = await restore.start("phone-new", [])
    assert state["state"] == "active"

    window = await restore.fetch_window("phone-new")
    assert len(window) == 1

    updated = await repo.get(existing.id)
    assert updated.device_id == "phone-new"

    assert await restore.acknowledge("phone-new", existing.id)
    final_state = await restore.get_state("phone-new")
    assert final_state["delivered"] == 1
    assert final_state["state"] == "done"
