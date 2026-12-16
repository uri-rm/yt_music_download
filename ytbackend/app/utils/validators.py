import re
from urllib.parse import urlparse

ALLOWED_YOUTUBE_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com",
    "youtu.be", "www.youtu.be",
}

DEVICE_ID_PATTERN = r"^[A-Za-z0-9_.-]{1,64}$"
_DEVICE_RE = re.compile(DEVICE_ID_PATTERN)


def validate_youtube_url(value: str) -> str:
    value = value.strip()
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or host not in ALLOWED_YOUTUBE_HOSTS:
        raise ValueError("La URL debe ser un enlace http(s) de YouTube")
    return value


def is_valid_device_id(value: str) -> bool:
    return bool(_DEVICE_RE.match(value))
