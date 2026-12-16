from pathlib import Path

import pytest

from app.services.processor import build_merge_command
from app.utils.files import safe_filename
from app.utils.validators import validate_youtube_url


@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=abc",
    "https://youtu.be/abc",
    "http://m.youtube.com/watch?v=abc",
    "https://music.youtube.com/watch?v=abc",
])
def test_valid_urls(url):
    assert validate_youtube_url(url) == url


@pytest.mark.parametrize("url", [
    "ftp://youtube.com/x", "https://youtube.com.evil.io/x", "https://example.com", "javascript:alert(1)", "abc",
])
def test_invalid_urls(url):
    with pytest.raises(ValueError):
        validate_youtube_url(url)


def test_safe_filename():
    assert safe_filename('a/b:c*"d?') == "abcd"
    assert safe_filename("") == "video"
    assert len(safe_filename("x" * 500)) <= 80


def test_merge_command_two_parts_copy():
    cmd = build_merge_command("ffmpeg", [Path("v.mp4"), Path("a.m4a")], Path("out.mp4"))
    assert cmd.count("-i") == 2
    assert ["-map", "0:v:0", "-map", "1:a:0"] == cmd[cmd.index("-map"):cmd.index("-map") + 4]
    assert "copy" in cmd and cmd[-1] == "out.mp4"


def test_merge_command_transcode_single_part():
    cmd = build_merge_command("ffmpeg", [Path("v.mp4")], Path("out.mp4"), transcode=True)
    assert "libx264" in cmd and "copy" not in cmd
