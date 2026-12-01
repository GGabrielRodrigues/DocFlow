import subprocess
from pathlib import Path

import pytest

from docflow.infra.audio import AudioNormalizationCanceled, FFmpegAudioNormalizer


class _CompletedProcess:
    returncode = 0

    def __init__(self, command: list[str]) -> None:
        Path(command[-1]).write_bytes(b"FLAC audio")

    def poll(self) -> int:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        return self.returncode


class _RunningProcess:
    returncode: int | None = None

    def poll(self) -> int | None:
        return self.returncode

    def terminate(self) -> None:
        self.returncode = -15

    def wait(self, timeout: float | None = None) -> int:
        if self.returncode is None:
            raise subprocess.TimeoutExpired("ffmpeg", timeout)
        return self.returncode


def test_normalizer_uses_streaming_url_and_cleans_temporary_audio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def start_process(command: list[str], **kwargs: object) -> _CompletedProcess:
        captured["command"] = command
        captured["kwargs"] = kwargs
        return _CompletedProcess(command)

    monkeypatch.setattr("docflow.infra.audio.subprocess.Popen", start_process)
    normalizer = FFmpegAudioNormalizer()

    with normalizer.normalize(
        "https://storage.example.test/signed/video.mp4",
        is_canceled=lambda: False,
    ) as audio_path:
        captured_path = audio_path
        command = captured["command"]
        assert isinstance(command, list)
        assert command[command.index("-i") + 1] == "https://storage.example.test/signed/video.mp4"
        assert command[command.index("-ac") + 1] == "1"
        assert command[command.index("-ar") + 1] == "16000"
        assert command[command.index("-c:a") + 1] == "flac"
        assert audio_path.stat().st_size > 0

    assert not captured_path.exists()


def test_normalizer_terminates_ffmpeg_and_cleans_up_on_cancel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = _RunningProcess()
    monkeypatch.setattr(
        "docflow.infra.audio.subprocess.Popen",
        lambda *args, **kwargs: process,
    )
    normalizer = FFmpegAudioNormalizer()

    with pytest.raises(AudioNormalizationCanceled):
        with normalizer.normalize(
            "https://storage.example.test/video.mp4", is_canceled=lambda: True
        ):
            pytest.fail("A saída não deve ser produzida após o cancelamento")

    assert process.returncode == -15
