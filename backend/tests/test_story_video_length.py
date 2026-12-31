"""O V-Book é vendido com 1 minuto e meio: a montagem ajusta os clipes até fechar o total."""

import shutil
import subprocess

import pytest

from app.config import Settings
from app.workers.handlers.video import concat_clips, story_clip_length


def test_new_book_closes_a_minute_and_a_half():
    total = Settings.model_fields["story_video_total_s"].default
    seconds = Settings.model_fields["story_video_clip_s"].default
    # 20 páginas, capa e contracapa: 22 clipes.
    assert total == 90
    assert story_clip_length(22, seconds, total) * 22 == pytest.approx(90)
    # Livro antigo de 16 páginas: 18 clipes de 5 s já dão 1 minuto e meio.
    assert story_clip_length(18, seconds, total) is None


def test_keeps_the_original_time_when_the_change_is_not_natural():
    assert story_clip_length(18, 5, 120) is None  # lento demais
    assert story_clip_length(22, 10, 90) is None  # cortaria demais
    assert story_clip_length(22, 5, 0) is None  # desligado
    assert story_clip_length(0, 5, 120) is None


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="sem ffmpeg")
@pytest.mark.parametrize("length", [0.8, 1.125])
def test_each_clip_fills_the_sold_length(tmp_path, length):
    clip = tmp_path / "clip.mp4"
    source = ["-f", "lavfi", "-i", "testsrc=s=320x240:d=1:r=30", "-pix_fmt", "yuv420p"]
    subprocess.run(["ffmpeg", "-y", "-v", "error", *source, str(clip)], check=True)
    movie = tmp_path / "movie.mp4"
    movie.write_bytes(concat_clips([clip.read_bytes()] * 4, size=200, seconds=1, length=length))
    probe = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0"]
    out = subprocess.run([*probe, str(movie)], capture_output=True, text=True, check=True).stdout
    assert float(out) == pytest.approx(4 * length, abs=0.15)
