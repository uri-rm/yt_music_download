"""Interfaz de procesamiento (reconstrucción) + implementación con ffmpeg."""
import asyncio
import logging
from pathlib import Path
from typing import Protocol, Sequence

from app.core.errors import ProcessingError

log = logging.getLogger(__name__)


class MediaProcessor(Protocol):
    async def to_mp3(
        self, source: Path, output: Path, *, title: str, thumbnail: Path | None = None
    ) -> None: ...


def build_merge_command(ffmpeg: str, parts: Sequence[Path], output: Path, transcode: bool = False) -> list[str]:
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
    for part in parts:
        cmd += ["-i", str(part)]
    if len(parts) == 2:
        cmd += ["-map", "0:v:0", "-map", "1:a:0"]
    else:
        cmd += ["-map", "0"]
    if transcode:
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac"]
    else:
        cmd += ["-c", "copy"]
    cmd += ["-movflags", "+faststart", str(output)]
    return cmd


def build_mp3_command(
    ffmpeg: str,
    source: Path,
    output: Path,
    *,
    title: str,
    bitrate_kbps: int,
    thumbnail: Path | None = None,
) -> list[str]:
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(source)]
    if thumbnail:
        cmd += ["-i", str(thumbnail)]
    cmd += ["-map", "0:a:0"]
    if thumbnail:
        cmd += [
            "-map", "1:0",
            "-c:a", "libmp3lame", "-b:a", f"{bitrate_kbps}k",
            "-c:v", "mjpeg", "-id3v2_version", "3",
            "-metadata", f"title={title}",
            "-metadata:s:v", "title=Cover",
            "-metadata:s:v", "comment=Cover (front)",
        ]
    else:
        cmd += [
            "-vn",
            "-c:a", "libmp3lame", "-b:a", f"{bitrate_kbps}k",
            "-id3v2_version", "3",
            "-metadata", f"title={title}",
        ]
    cmd.append(str(output))
    return cmd


class FfmpegProcessor:
    def __init__(self, ffmpeg_path: str = "ffmpeg", bitrate_kbps: int = 192):
        self.ffmpeg = ffmpeg_path
        self.bitrate_kbps = bitrate_kbps

    async def to_mp3(
        self, source: Path, output: Path, *, title: str, thumbnail: Path | None = None
    ) -> None:
        output.parent.mkdir(parents=True, exist_ok=True)
        rc, err = await self._run(
            build_mp3_command(
                self.ffmpeg, source, output, title=title,
                bitrate_kbps=self.bitrate_kbps, thumbnail=thumbnail,
            )
        )
        if rc != 0 and thumbnail:
            log.warning("ffmpeg con carátula falló (%s); reintentando sin carátula", err.strip())
            rc, err = await self._run(
                build_mp3_command(
                    self.ffmpeg, source, output, title=title,
                    bitrate_kbps=self.bitrate_kbps, thumbnail=None,
                )
            )
        if rc != 0:
            raise ProcessingError(f"ffmpeg falló: {err.strip()}")

    @staticmethod
    async def _run(cmd: list[str]) -> tuple[int, str]:
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
        except FileNotFoundError as exc:
            raise ProcessingError("ffmpeg no está instalado") from exc
        _, stderr = await proc.communicate()
        return proc.returncode or 0, stderr.decode(errors="replace")[-800:]
