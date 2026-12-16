import fakeredis.aioredis
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.container import Container
from app.core.config import Settings
from app.main import create_app
from app.queues.backup import make_backup_queue
from app.queues.delivery import DeliveryQueues
from app.services.backup_service import BackupProcessor
from app.services.delivery_service import DeliveryService
from app.services.download_service import DownloadService
from tests.fakes import FakeBackupService, FakeDownloader, FakeProcessor, InMemoryDownloadRepository


@pytest.fixture
def settings(tmp_path):
    return Settings(
        _env_file=None,
        storage_dir=tmp_path / "storage",
        tmp_dir=tmp_path / "tmp",
        enable_drive_backup=True,
        api_key=None,
    )


@pytest_asyncio.fixture
async def redis():
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    yield client
    await client.flushall()
    await client.aclose()


@pytest.fixture
def repo():
    return InMemoryDownloadRepository()


@pytest.fixture
def downloader():
    return FakeDownloader()


@pytest.fixture
def backup_service():
    return FakeBackupService()


@pytest.fixture
def container(settings, redis, repo, downloader) -> Container:
    delivery_queues = DeliveryQueues(redis)
    backup_queue = make_backup_queue(redis)
    delivery_service = DeliveryService(repo, delivery_queues, settings.delivery_batch_size)
    download_service = DownloadService(
        repo, downloader, FakeProcessor(), delivery_service, backup_queue, settings
    )
    return Container(
        settings, redis, repo, delivery_queues, backup_queue, delivery_service, download_service
    )


@pytest.fixture
def backup_processor(container, backup_service):
    return BackupProcessor(
        container.repo, container.backup_queue, backup_service, max_attempts=3, retry_base_seconds=10
    )


@pytest_asyncio.fixture
async def client(container):
    app = create_app(container)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
