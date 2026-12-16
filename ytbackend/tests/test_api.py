from pathlib import Path

from app.domain.models import Download

URL = "https://youtu.be/abc"


async def test_full_flow(client, container):
    r = await client.post("/api/v1/downloads", json={"url": URL, "device_id": "phone-1"})
    assert r.status_code == 202
    download_id = r.json()["id"]

    # (ASGITransport espera a las background tasks, así que ya terminó)
    r = await client.get(f"/api/v1/downloads/{download_id}")
    body = r.json()
    assert body["status"] == "READY"
    assert body["delivery_status"] == "PENDING"
    assert body["backup_status"] == "QUEUED"

    # Señal de reconexión del teléfono
    r = await client.post("/api/v1/devices/phone-1/ready")
    assert r.status_code == 200
    assert r.json()["count"] == 1
    item = r.json()["items"][0]
    assert item["file_ext"] == "mp3"
    assert item["thumbnail_url"] == f"/api/v1/downloads/{download_id}/thumbnail"

    f = await client.get(item["file_url"])
    assert f.status_code == 200
    assert f.headers["content-type"].startswith("audio/mpeg")
    assert f.content == b"FAKE_MP3"

    thumb = await client.get(item["thumbnail_url"])
    assert thumb.status_code == 200
    assert thumb.headers["content-type"].startswith("image/jpeg")
    assert thumb.content == b"JPEG"

    r = await client.post(f"/api/v1/downloads/{download_id}/ack")
    assert r.json()["delivery_status"] == "DELIVERED"

    r = await client.post("/api/v1/devices/phone-1/ready", json={"limit": 5})
    assert r.json()["count"] == 0


async def test_rejects_non_youtube_url(client):
    r = await client.post("/api/v1/downloads", json={"url": "https://evil.example/x", "device_id": "phone-1"})
    assert r.status_code == 422


async def test_rejects_bad_device_id(client):
    r = await client.post("/api/v1/downloads", json={"url": URL, "device_id": "a:b"})
    assert r.status_code == 422
    r = await client.post("/api/v1/devices/bad id/ready")
    assert r.status_code == 422


async def test_unknown_download_404(client):
    assert (await client.get("/api/v1/downloads/nope")).status_code == 404
    assert (await client.post("/api/v1/downloads/nope/ack")).status_code == 404


async def test_file_not_ready_409(client, container):
    d = await container.repo.add(Download(url=URL, device_id="phone-1"))
    assert (await client.get(f"/api/v1/downloads/{d.id}/file")).status_code == 409


async def test_api_key_enforced(client, container):
    container.settings = container.settings.model_copy(update={"api_key": "secret"})
    payload = {"url": URL, "device_id": "phone-1"}
    assert (await client.post("/api/v1/downloads", json=payload)).status_code == 401
    ok = await client.post("/api/v1/downloads", json=payload, headers={"X-API-Key": "secret"})
    assert ok.status_code == 202


async def test_failed_download_reported(client, container, downloader):
    downloader.fail = True
    r = await client.post("/api/v1/downloads", json={"url": URL, "device_id": "phone-1"})
    body = (await client.get(f"/api/v1/downloads/{r.json()['id']}")).json()
    assert body["status"] == "FAILED" and body["error"]
    assert (await client.post("/api/v1/devices/phone-1/ready")).json()["count"] == 0


async def test_manual_backup_retry(client, container):
    r = await client.post("/api/v1/downloads", json={"url": URL, "device_id": "phone-1"})
    download_id = r.json()["id"]
    await container.repo.update(download_id, backup_status="FAILED")
    r = await client.post(f"/api/v1/downloads/{download_id}/backup/retry")
    assert r.status_code == 202 and r.json()["backup_status"] == "QUEUED"


async def test_health(client):
    assert (await client.get("/health")).json() == {"status": "ok"}


async def test_thumbnail_404_without_cover(client, container):
    d = await container.repo.add(Download(url=URL, device_id="phone-1"))
    r = await client.get(f"/api/v1/downloads/{d.id}/thumbnail")
    assert r.status_code == 404


async def test_old_mp4_file_media_type(client, container):
    d = await container.repo.add(
        Download(
            id="old-download",
            url=URL,
            device_id="phone-1",
            status="READY",
            file_path=str(container.settings.storage_dir / "old-download.mp4"),
            file_size=10,
        )
    )
    container.settings.storage_dir.mkdir(parents=True, exist_ok=True)
    Path(d.file_path).write_bytes(b"OLD_MP4")
    r = await client.get(f"/api/v1/downloads/{d.id}/file")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("video/mp4")
