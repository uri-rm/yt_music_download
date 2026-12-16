import shutil
from pathlib import Path

from app.domain.models import BackupStatus, DeliveryStatus, Download


class StorageCleaner:
    def __init__(self, storage_dir: Path, tmp_dir: Path):
        self.storage_dir = storage_dir
        self.tmp_dir = tmp_dir

    def should_clean(self, download: Download) -> bool:
        if download.delivery_status != DeliveryStatus.DELIVERED:
            return False
        if download.backup_status == BackupStatus.DISABLED:
            return True
        return download.backup_status == BackupStatus.UPLOADED

    def clean(self, download: Download) -> None:
        if not self.should_clean(download):
            return
        if download.file_path:
            path = Path(download.file_path)
            try:
                path.unlink(missing_ok=True)
            except OSError:
                return
        if download.thumbnail_path:
            try:
                Path(download.thumbnail_path).unlink(missing_ok=True)
            except OSError:
                pass

        download.file_path = None
        download.thumbnail_path = None
        self._remove_empty(self.storage_dir)

    def sweep(self) -> None:
        for directory in (self.tmp_dir, self.storage_dir):
            if not directory.exists():
                continue
            for path in directory.rglob("*"):
                if path.is_file() and (path.suffix == ".part" or path.name.endswith(".part")):
                    try:
                        path.unlink()
                    except OSError:
                        pass
            self._remove_empty(directory)

    @staticmethod
    def _remove_empty(directory: Path) -> None:
        if not directory.exists():
            return
        for path in sorted(directory.rglob("*"), reverse=True):
            if path.is_dir():
                try:
                    path.rmdir()
                except OSError:
                    pass
