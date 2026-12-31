"""O V-Book é vendido com 2 minutos: os clipes rodam um pouco mais devagar até fechar o total."""

import shutil
import subprocess

import pytest

from app.config import Settings
from app.workers.handlers.video import concat_clips, story_clip_length


def test_new_book_closes_two_minutes():
    total = Settings.model_fields["story_video_total_s"].default
    seconds = Settings.model_fields["story_video_clip_s"].default
    # 20 páginas, capa e contracapa: 22 clipes.
    assert total == 120
    assert story_clip_length(22, seconds, total) * 22 == pytest.approx(120)


def test_keeps_the_original_time_when_the_stretch_is_not_natural():
    assert story_clip_length(18, 5, 120) is None  # livro antigo de 16 páginas
    assert story_clip_length(22, 10, 120) is None  # já passa de 2 minutos
    assert story_clip_length(22, 5, 0) is None  # desligado
    assert story_clip_length(0, 5, 120) is None


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="sem ffmpeg")
def test_each_clip_fills_the_sold_length(tmp_path):
    clip = tmp_path / "clip.mp4"
    source = ["-f", "lavfi", "-i", "testsrc=s=320x240:d=1:r=30", "-pix_fmt", "yuv420p"]
    subprocess.run(["ffmpeg", "-y", "-v", "error", *source, str(clip)], check=True)
    movie = tmp_path / "movie.mp4"
    movie.write_bytes(concat_clips([clip.read_bytes()] * 4, size=200, seconds=1, length=1.125))
    probe = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0"]
    out = subprocess.run([*probe, str(movie)], capture_output=True, text=True, check=True).stdout
    assert float(out) == pytest.approx(4.5, abs=0.1)
