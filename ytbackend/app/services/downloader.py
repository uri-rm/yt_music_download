"""Interfaz de descarga + implementación con yt-dlp.

El vídeo se baja *por partes*: cada stream (vídeo / audio) se descarga por separado,
en chunks HTTP (http_chunk_size) y con fragmentos concurrentes. La reconstrucción
(unir las partes) la hace después MediaProcessor (ffmpeg).
"""
import asyncio
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.core.config import Settings
from app.core.errors import DownloadError

log = logging.getLogger(__name__)


@dataclass
class DownloadedMedia:
    title: str
    video_id: str | None
    duration: float | None
    parts: list[Path]  # orden: vídeo primero, audio después (si hay dos)
    thumbnail: Path | None = None


class MediaDownloader(Protocol):
    async def download(self, url: str, workdir: Path) -> DownloadedMedia: ...


class YtDlpDownloader:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def download(self, url: str, workdir: Path) -> DownloadedMedia:
        workdir.mkdir(parents=True, exist_ok=True)
        try:
            return await asyncio.to_thread(self._download_sync, url, workdir)
        except DownloadError:
            raise
        except Exception as exc:  # yt_dlp.utils.DownloadError, red, etc.
            raise DownloadError(str(exc)) from exc

    def _base_opts(self) -> dict:
        return {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "retries": 10,
            "fragment_retries": 10,
            "http_chunk_size": self.settings.ytdlp_http_chunk_size,
            "concurrent_fragment_downloads": self.settings.ytdlp_concurrent_fragments,
        }

    def _download_sync(self, url: str, workdir: Path) -> DownloadedMedia:
        from yt_dlp import YoutubeDL  # import perezoso: facilita los tests

        with YoutubeDL({**self._base_opts(), "format": self.settings.ytdlp_format}) as ydl:
            info = ydl.extract_info(url, download=False)

        requested = info.get("requested_formats") or [info]
        page_url = info.get("webpage_url") or url
        parts: list[Path] = []
        for index, fmt in enumerate(requested):
            format_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(fmt["format_id"]))
            opts = {
                **self._base_opts(),
                "format": str(fmt["format_id"]),
                "outtmpl": str(workdir / f"part{index}_{format_id}.%(ext)s"),
            }
            with YoutubeDL(opts) as ydl:
                ydl.download([page_url])
            parts.append(self._find_part(workdir, index))

        thumbnail = self._download_thumbnail(info, workdir)
        return DownloadedMedia(
            title=info.get("title") or "video",
            video_id=info.get("id"),
            duration=info.get("duration"),
            parts=parts,
            thumbnail=thumbnail,
        )

    def _download_thumbnail(self, info: dict, workdir: Path) -> Path | None:
        try:
            from urllib.request import Request, urlopen

            thumbnails = info.get("thumbnails") or []
            if info.get("thumbnail"):
                thumbnails = [*thumbnails, {"url": info["thumbnail"]}]
            url = next(
                (
                    item.get("url")
                    for item in sorted(
                        thumbnails,
                        key=lambda item: (item.get("width") or 0) * (item.get("height") or 0),
                        reverse=True,
                    )
                    if item.get("url")
                ),
                None,
            )
            if not url:
                return None
            request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(request, timeout=20) as response:
                data = response.read()
            if not data:
                return None
            thumbnail = workdir / "thumbnail.jpg"
            thumbnail.write_bytes(data)
            return thumbnail
        except Exception as exc:
            log.warning("No se pudo descargar la miniatura: %s", exc)
            return None

    @staticmethod
    def _find_part(workdir: Path, index: int) -> Path:
        candidates = [
            p for p in workdir.glob(f"part{index}_*")
            if p.suffix not in {".part", ".ytdl", ".temp"}
        ]
        if not candidates:
            raise DownloadError(f"No se encontró el archivo de la parte {index}")
        return max(candidates, key=lambda p: p.stat().st_size)
