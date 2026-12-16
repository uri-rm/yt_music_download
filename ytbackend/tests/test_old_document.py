from app.domain.models import Download


def test_old_download_fields_are_ignored():
    download = Download.model_validate({
        "id": "old",
        "url": "https://youtu.be/abc",
        "device_id": "phone-1",
        "file_size": 123,
        "thumbnail_path": "/old/cover.jpg",
        "unknown_old_field": "ignored",
    })
    assert download.id == "old"
