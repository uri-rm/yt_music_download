from beanie import Document, Indexed

from app.domain.models import DownloadFields


class DownloadDocument(Document, DownloadFields):
    download_id: Indexed(str, unique=True)  # type: ignore[valid-type]

    class Settings:
        name = "downloads"
