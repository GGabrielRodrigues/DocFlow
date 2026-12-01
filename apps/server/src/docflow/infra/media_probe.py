from __future__ import annotations

import json
import subprocess
from typing import Any

from docflow.domain.media import MediaMetadata, MediaValidationError


class FFprobeMetadataExtractor:
    def __init__(self, executable: str = "ffprobe", timeout_seconds: float = 120) -> None:
        self.executable = executable
        self.timeout_seconds = timeout_seconds

    def extract(self, media_url: str) -> MediaMetadata:
        result = subprocess.run(
            [
                self.executable,
                "-v",
                "error",
                "-show_entries",
                "format=duration:stream=codec_type,codec_name,width,height,duration",
                "-of",
                "json",
                media_url,
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=self.timeout_seconds,
        )
        if result.returncode != 0:
            raise MediaValidationError("O arquivo está corrompido ou não é uma mídia válida")

        try:
            probe = json.loads(result.stdout)
            return self._metadata(probe)
        except (AttributeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
            raise MediaValidationError(
                "O arquivo está corrompido ou não é uma mídia válida"
            ) from error

    @staticmethod
    def _metadata(probe: Any) -> MediaMetadata:
        streams = probe["streams"]
        if not isinstance(streams, list) or not streams:
            raise ValueError("ffprobe não encontrou streams")

        format_info = probe.get("format") or {}
        duration_value = format_info.get("duration")
        if duration_value is None:
            durations = [
                float(stream["duration"])
                for stream in streams
                if stream.get("duration") is not None
            ]
            duration_value = max(durations) if durations else None
        duration = float(duration_value) if duration_value is not None else 0

        audio_stream = next(
            (stream for stream in streams if stream.get("codec_type") == "audio"),
            None,
        )
        video_stream = next(
            (stream for stream in streams if stream.get("codec_type") == "video"),
            None,
        )
        return MediaMetadata(
            duration_seconds=duration,
            has_audio=audio_stream is not None,
            audio_codec=audio_stream.get("codec_name") if audio_stream else None,
            video_codec=video_stream.get("codec_name") if video_stream else None,
            width=video_stream.get("width") if video_stream else None,
            height=video_stream.get("height") if video_stream else None,
        )
