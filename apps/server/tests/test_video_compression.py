from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from docflow.core.celery import (
    CELERY_TASK_ROUTES,
    COMPRESSION_TIME_LIMIT_MARGIN_SECONDS,
    JOB_RUN_TASK,
    VIDEO_COMPRESSION_TASK,
    create_celery_app,
    job_task_name,
)
from docflow.core.config import Settings
from docflow.domain.compression import (
    CompressionInputError,
    CompressionProfile,
    compressed_filename,
    profile_spec,
    progress_fraction,
    validate_compression_source,
)
from docflow.domain.jobs import JobType
from docflow.infra.compression import (
    FFmpegVideoCompressor,
    VideoCompressionCanceled,
    VideoCompressionTimeout,
    build_ffmpeg_command,
    parse_progress_line,
)

HAS_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
requires_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg/ffprobe indisponíveis")


def make_video(path: Path, *, with_video: bool = True) -> Path:
    """Fixture pequena gerada em tempo de teste: 2 s, 320x240, com tom de 440 Hz."""
    command = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
    if with_video:
        command += ["-f", "lavfi", "-i", "testsrc=size=320x240:rate=10:duration=2"]
    command += ["-f", "lavfi", "-i", "sine=frequency=440:duration=2"]
    if with_video:
        command += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    command += ["-c:a", "aac", "-shortest", str(path)]
    subprocess.run(command, check=True, timeout=60)
    return path


# --- Domínio ---------------------------------------------------------------------------


def test_compressed_filename_never_reuses_the_original_name() -> None:
    assert compressed_filename("reuniao.mov", "LIGHT") == "reuniao-leve.mp4"
    assert compressed_filename("reuniao.mp4", "HIGH_QUALITY") == "reuniao-alta-qualidade.mp4"
    assert compressed_filename("ata.final.mkv", "AUDIO_ONLY") == "ata.final-somente-audio.m4a"
    assert len(compressed_filename("a" * 300 + ".mp4", "LIGHT")) <= 255


def test_compression_source_rules() -> None:
    validate_compression_source("LIGHT", status="READY", has_audio=True, video_codec="h264")
    validate_compression_source("AUDIO_ONLY", status="READY", has_audio=True, video_codec=None)
    with pytest.raises(CompressionInputError, match="status"):
        validate_compression_source(
            "LIGHT", status="PROCESSING", has_audio=True, video_codec="h264"
        )
    with pytest.raises(CompressionInputError, match="não contém vídeo"):
        validate_compression_source(
            "HIGH_QUALITY", status="READY", has_audio=True, video_codec=None
        )
    with pytest.raises(CompressionInputError, match="áudio"):
        validate_compression_source(
            "AUDIO_ONLY", status="READY", has_audio=False, video_codec="h264"
        )
    with pytest.raises(CompressionInputError, match="desconhecido"):
        profile_spec("ULTRA")


def test_ffmpeg_progress_parsing() -> None:
    assert parse_progress_line("out_time_us=1500000\n") == 1.5
    assert parse_progress_line("out_time_ms=500000") == 0.5
    assert parse_progress_line("out_time_us=N/A") is None
    assert parse_progress_line("progress=continue") is None
    assert progress_fraction(30, 60) == 0.5
    assert progress_fraction(90, 60) == 1.0
    assert progress_fraction(10, None) is None


def test_ffmpeg_command_per_profile_limits_cpu_and_never_upscales() -> None:
    output = Path("/tmp/saida.mp4")
    light = build_ffmpeg_command("ffmpeg", "https://s3/x", output, profile_spec("LIGHT"), threads=2)
    assert light[light.index("-progress") + 1] == "pipe:1"
    assert light[light.index("-c:v") + 1] == "libx264"
    assert light[light.index("-crf") + 1] == "28"
    assert "min(720" in light[light.index("-vf") + 1]
    assert light[light.index("-threads") + 1] == "2"
    assert light[-1] == str(output)

    high = build_ffmpeg_command("ffmpeg", "u", output, profile_spec("HIGH_QUALITY"), threads=0)
    assert "min(1080" in high[high.index("-vf") + 1]
    assert "-threads" not in high

    audio = build_ffmpeg_command("ffmpeg", "u", output, profile_spec("AUDIO_ONLY"), threads=1)
    assert "-vn" in audio and "-c:v" not in audio
    assert audio[audio.index("-c:a") + 1] == "aac"


def test_compression_task_runs_on_cpu_queue() -> None:
    assert CELERY_TASK_ROUTES["docflow.tasks.cpu.*"] == {"queue": "cpu"}
    assert VIDEO_COMPRESSION_TASK.startswith("docflow.tasks.cpu.")
    assert job_task_name(JobType.VIDEO_COMPRESSION.value) == VIDEO_COMPRESSION_TASK
    assert job_task_name(JobType.TRANSCRIPTION.value) == JOB_RUN_TASK
    app = create_celery_app(
        Settings(celery_broker_url="memory://", celery_result_backend="cache+memory://")
    )
    task = app.tasks[VIDEO_COMPRESSION_TASK]
    # O Celery reaproveita as opções da primeira criação da task no processo; vale a
    # relação: limite duro > limite suave > margem sobre o tempo do FFmpeg.
    assert task.time_limit > task.soft_time_limit > COMPRESSION_TIME_LIMIT_MARGIN_SECONDS
    assert app.amqp.router.route({}, VIDEO_COMPRESSION_TASK)["queue"].name == "cpu"


# --- FFmpeg ----------------------------------------------------------------------------


@requires_ffmpeg
@pytest.mark.parametrize("profile", list(CompressionProfile))
def test_ffmpeg_compressor_generates_new_file_and_cleans_up(
    tmp_path: Path, profile: CompressionProfile
) -> None:
    source = make_video(tmp_path / "original.mp4")
    original_bytes = source.read_bytes()
    progress: list[float] = []
    compressor = FFmpegVideoCompressor(timeout_seconds=60, threads=1)

    with compressor.compress(
        str(source),
        profile,
        duration_seconds=2.0,
        is_canceled=lambda: False,
        on_progress=progress.append,
    ) as output_path:
        kept_path = output_path
        assert output_path.is_file() and output_path.stat().st_size > 0
        assert output_path.suffix == f".{profile_spec(profile).extension}"
        probe = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type",
                "-of",
                "csv=p=0",
                str(output_path),
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()
        assert "audio" in probe
        assert ("video" in probe) is (profile != CompressionProfile.AUDIO_ONLY)

    assert progress and progress[-1] == 1.0
    assert all(0 <= value <= 1 for value in progress)
    assert not kept_path.exists() and not kept_path.parent.exists()
    assert source.read_bytes() == original_bytes


class _RunningProcess:
    returncode: int | None = None
    stdout = iter(["out_time_us=1000000\n"])

    def poll(self) -> int | None:
        return self.returncode

    def terminate(self) -> None:
        self.returncode = -15

    def kill(self) -> None:
        self.returncode = -9

    def wait(self, timeout: float | None = None) -> int:
        if self.returncode is None:
            raise subprocess.TimeoutExpired("ffmpeg", timeout or 0)
        return self.returncode


def test_compressor_terminates_ffmpeg_on_cancel(monkeypatch: pytest.MonkeyPatch) -> None:
    process = _RunningProcess()
    monkeypatch.setattr(
        "docflow.infra.compression.subprocess.Popen", lambda *args, **kwargs: process
    )
    with pytest.raises(VideoCompressionCanceled):
        with FFmpegVideoCompressor().compress(
            "https://s3/x",
            "LIGHT",
            duration_seconds=10,
            is_canceled=lambda: True,
            on_progress=lambda fraction: None,
        ):
            pytest.fail("Não deve haver saída após o cancelamento")
    assert process.returncode == -15


def test_compressor_enforces_time_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    process = _RunningProcess()
    monkeypatch.setattr(
        "docflow.infra.compression.subprocess.Popen", lambda *args, **kwargs: process
    )
    with pytest.raises(VideoCompressionTimeout):
        with FFmpegVideoCompressor(timeout_seconds=0.01).compress(
            "https://s3/x",
            "LIGHT",
            duration_seconds=10,
            is_canceled=lambda: False,
            on_progress=lambda fraction: None,
        ):
            pytest.fail("Não deve haver saída após o tempo limite")
    assert process.returncode == -15


def test_s3_upload_file_uses_multipart_above_one_part(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import docflow.infra.storage as storage_module
    from docflow.infra.storage import S3ObjectStorage

    monkeypatch.setattr(storage_module, "SERVER_UPLOAD_PART_SIZE", 4)
    calls: list[tuple[str, dict[str, str] | None, bytes | None]] = []

    def fake_request(
        self, method, bucket, key, *, query=None, headers=None, body=None, return_headers=False
    ):
        calls.append((method, query, body))
        if query and "uploads" in query:
            return (
                b"<InitiateMultipartUploadResult><UploadId>up-1</UploadId>"
                b"</InitiateMultipartUploadResult>"
            )
        if return_headers:
            return {"ETag": f'"etag-{query["partNumber"]}"'}
        return b""

    monkeypatch.setattr(S3ObjectStorage, "_request", fake_request)
    storage = S3ObjectStorage(endpoint="http://silo:9000", access_key="a", secret_key="b")
    small = tmp_path / "small.bin"
    small.write_bytes(b"abc")
    assert storage.upload_file(bucket="b", key="k1", path=small, content_type="video/mp4") == 3
    assert calls[-1][0] == "PUT" and calls[-1][1] is None

    calls.clear()
    large = tmp_path / "large.bin"
    large.write_bytes(b"0123456789")
    assert storage.upload_file(bucket="b", key="k2", path=large, content_type="video/mp4") == 10
    parts = [call for call in calls if call[0] == "PUT"]
    assert [call[2] for call in parts] == [b"0123", b"4567", b"89"]
    complete = calls[-1]
    assert complete[0] == "POST" and complete[1] == {"uploadId": "up-1"}
    assert b'"etag-3"' in (complete[2] or b"")
