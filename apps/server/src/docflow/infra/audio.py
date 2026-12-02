from __future__ import annotations

import subprocess
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any


class AudioNormalizationError(RuntimeError):
    pass


class AudioNormalizationCanceled(RuntimeError):
    pass


class FFmpegAudioNormalizer:
    def __init__(self, executable: str = "ffmpeg", timeout_seconds: float = 14_400) -> None:
        self.executable = executable
        self.timeout_seconds = timeout_seconds

    @contextmanager
    def normalize(
        self,
        media_url: str,
        *,
        is_canceled: Callable[[], bool],
    ) -> Iterator[Path]:
        with tempfile.TemporaryDirectory(prefix="docflow-transcription-") as temp_dir:
            output_path = Path(temp_dir) / "audio.flac"
            process = subprocess.Popen(
                [
                    self.executable,
                    "-nostdin",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-i",
                    media_url,
                    "-vn",
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    "-c:a",
                    "flac",
                    str(output_path),
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            deadline = time.monotonic() + self.timeout_seconds
            while process.poll() is None:
                if is_canceled():
                    _stop_process(process)
                    raise AudioNormalizationCanceled()
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    _stop_process(process)
                    raise AudioNormalizationError(
                        "O FFmpeg excedeu o tempo limite de extração do áudio"
                    )
                try:
                    process.wait(timeout=min(1, remaining))
                except subprocess.TimeoutExpired:
                    continue

            if process.returncode != 0:
                raise AudioNormalizationError(
                    "Não foi possível extrair o áudio da mídia com FFmpeg"
                )

            if not output_path.is_file() or output_path.stat().st_size == 0:
                raise AudioNormalizationError("O FFmpeg não gerou um arquivo de áudio")
            yield output_path


def _stop_process(process: subprocess.Popen[Any]) -> None:
    if process.poll() is not None:
        return
    try:
        process.terminate()
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            process.kill()
        except ProcessLookupError:
            pass
        process.wait()
