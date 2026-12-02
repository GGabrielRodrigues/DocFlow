"""Compressão de vídeo com FFmpeg (WK-09).

Lê a mídia por URL assinada interna (sem baixar o original inteiro para memória),
grava a saída num diretório temporário removido ao sair do contexto e informa o
progresso a partir de `-progress pipe:1`.
"""

from __future__ import annotations

import logging
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO

from docflow.domain.compression import (
    CompressionProfile,
    CompressionProfileSpec,
    profile_spec,
    progress_fraction,
)
from docflow.infra.audio import _stop_process

STDERR_TAIL_BYTES = 2000
logger = logging.getLogger("docflow.compression")


class VideoCompressionError(RuntimeError):
    pass


class VideoCompressionTimeout(VideoCompressionError):
    """Tempo limite atingido: refazer custaria o mesmo tempo, então não há retentativa."""


class VideoCompressionCanceled(RuntimeError):
    pass


def build_ffmpeg_command(
    executable: str,
    media_url: str,
    output_path: Path,
    spec: CompressionProfileSpec,
    *,
    threads: int,
) -> list[str]:
    command = [
        executable,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostats",
        "-progress",
        "pipe:1",
        "-y",
        "-i",
        media_url,
    ]
    if spec.requires_video:
        assert spec.max_height is not None
        assert spec.video_crf is not None
        assert spec.video_preset is not None
        # Nunca amplia: limita a altura e mantém dimensões pares (exigência do H.264).
        scale = f"scale=-2:'min({spec.max_height},trunc(ih/2)*2)'"
        command += [
            "-map",
            "0:v:0",
            "-map",
            "0:a:0?",
            "-vf",
            scale,
            "-c:v",
            "libx264",
            "-preset",
            spec.video_preset,
            "-crf",
            str(spec.video_crf),
            "-pix_fmt",
            "yuv420p",
        ]
    else:
        command += ["-map", "0:a:0", "-vn"]
    command += [
        "-c:a",
        "aac",
        "-b:a",
        spec.audio_bitrate,
        "-sn",
        "-dn",
        "-map_metadata",
        "-1",
        "-movflags",
        "+faststart",
    ]
    if threads > 0:
        command += ["-threads", str(threads)]
    command.append(str(output_path))
    return command


def parse_progress_line(line: str) -> float | None:
    """Segundos já processados de uma linha de `-progress` (`out_time_us`/`out_time_ms`).

    Apesar do nome, `out_time_ms` também vem em microssegundos no FFmpeg.
    """
    key, _, value = line.strip().partition("=")
    if key not in ("out_time_us", "out_time_ms"):
        return None
    try:
        microseconds = int(value)
    except ValueError:
        return None
    if microseconds < 0:
        return None
    return microseconds / 1_000_000


class FFmpegVideoCompressor:
    def __init__(
        self,
        executable: str = "ffmpeg",
        timeout_seconds: float = 14_400,
        threads: int = 2,
    ) -> None:
        self.executable = executable
        self.timeout_seconds = timeout_seconds
        self.threads = threads

    @contextmanager
    def compress(
        self,
        media_url: str,
        profile: CompressionProfile | str,
        *,
        duration_seconds: float | None,
        is_canceled: Callable[[], bool],
        on_progress: Callable[[float], None],
    ) -> Iterator[Path]:
        """Gera o arquivo comprimido e o entrega enquanto o contexto estiver aberto.

        `on_progress` recebe a fração concluída (0–1) e é chamado na thread do chamador.
        """
        spec = profile_spec(profile)
        with tempfile.TemporaryDirectory(prefix="docflow-compression-") as temp_dir:
            output_path = Path(temp_dir) / f"output.{spec.extension}"
            stderr_path = Path(temp_dir) / "ffmpeg.log"
            with stderr_path.open("wb") as stderr_file:
                process = subprocess.Popen(
                    build_ffmpeg_command(
                        self.executable,
                        media_url,
                        output_path,
                        spec,
                        threads=self.threads,
                    ),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=stderr_file,
                    text=True,
                )
                latest: list[float] = []
                reader = threading.Thread(
                    target=_read_progress,
                    args=(process.stdout, latest),
                    daemon=True,
                )
                reader.start()
                try:
                    self._wait(process, latest, duration_seconds, is_canceled, on_progress)
                finally:
                    _stop_process(process)
                    reader.join(timeout=5)

            if process.returncode != 0:
                # A saída de erro pode citar a URL assinada: só vai para o log, redigida.
                logger.warning(
                    "FFmpeg falhou ao comprimir (código %s): %s",
                    process.returncode,
                    _stderr_tail(stderr_path).replace(media_url, "<media-url>"),
                )
                raise VideoCompressionError("O FFmpeg não conseguiu comprimir a mídia")
            if not output_path.is_file() or output_path.stat().st_size == 0:
                raise VideoCompressionError("O FFmpeg não gerou o arquivo comprimido")
            on_progress(1.0)
            yield output_path

    def _wait(
        self,
        process: subprocess.Popen[str],
        latest: list[float],
        duration_seconds: float | None,
        is_canceled: Callable[[], bool],
        on_progress: Callable[[float], None],
    ) -> None:
        deadline = time.monotonic() + self.timeout_seconds
        reported: float | None = None
        while process.poll() is None:
            if is_canceled():
                _stop_process(process)
                raise VideoCompressionCanceled()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                _stop_process(process)
                raise VideoCompressionTimeout(
                    "A compressão excedeu o tempo limite de processamento"
                )
            if latest:
                fraction = progress_fraction(latest[-1], duration_seconds)
                if fraction is not None and fraction != reported:
                    reported = fraction
                    on_progress(fraction)
            try:
                process.wait(timeout=min(1, remaining))
            except subprocess.TimeoutExpired:
                continue


def _read_progress(stream: IO[str] | None, latest: list[float]) -> None:
    if stream is None:
        return
    for line in stream:
        seconds = parse_progress_line(line)
        if seconds is not None:
            latest.append(seconds)
            # Só o último valor interessa; evita crescer sem limite em vídeos longos.
            del latest[:-1]


def _stderr_tail(path: Path) -> str:
    try:
        data = path.read_bytes()[-STDERR_TAIL_BYTES:]
    except OSError:
        return ""
    return data.decode("utf-8", "replace").strip()
