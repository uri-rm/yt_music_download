from pathlib import Path

from app.services.processor import build_mp3_command


def test_build_mp3_command_with_thumbnail(tmp_path):
    source = tmp_path / "source.m4a"
    thumb = tmp_path / "cover.jpg"
    output = tmp_path / "song.mp3"
    cmd = build_mp3_command(
        "ffmpeg", source, output, title="Mi canción", bitrate_kbps=192, thumbnail=thumb
    )
    assert "-map" in cmd and "1:0" in cmd
    assert "libmp3lame" in cmd
    assert "192k" in cmd
    assert "mjpeg" in cmd
    assert "title=Mi canción" in cmd
    assert "title=Cover" in cmd
    assert "comment=Cover (front)" in cmd


def test_build_mp3_command_without_thumbnail(tmp_path):
    source = tmp_path / "source.m4a"
    output = tmp_path / "song.mp3"
    cmd = build_mp3_command(
        "ffmpeg", source, output, title="Mi canción", bitrate_kbps=128, thumbnail=None
    )
    assert "-vn" in cmd
    assert "-map" in cmd and "0:a:0" in cmd
    assert "libmp3lame" in cmd
    assert "128k" in cmd
