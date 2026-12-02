"""Compressão de vídeo (RF-08, RN-18): perfis e regras puras, sem FFmpeg."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePath


class CompressionProfile(StrEnum):
    LIGHT = "LIGHT"
    HIGH_QUALITY = "HIGH_QUALITY"
    AUDIO_ONLY = "AUDIO_ONLY"


class CompressionInputError(ValueError):
    """Pedido de compressão que nunca vai dar certo (não adianta retentar)."""


@dataclass(frozen=True, slots=True)
class CompressionProfileSpec:
    profile: CompressionProfile
    label: str
    filename_suffix: str
    extension: str
    content_type: str
    requires_video: bool
    # Altura máxima do vídeo de saída (sem ampliar vídeos menores).
    max_height: int | None
    video_crf: int | None
    video_preset: str | None
    audio_bitrate: str


PROFILE_SPECS: dict[CompressionProfile, CompressionProfileSpec] = {
    CompressionProfile.LIGHT: CompressionProfileSpec(
        profile=CompressionProfile.LIGHT,
        label="Reunião – leve",
        filename_suffix="leve",
        extension="mp4",
        content_type="video/mp4",
        requires_video=True,
        max_height=720,
        video_crf=28,
        video_preset="veryfast",
        audio_bitrate="96k",
    ),
    CompressionProfile.HIGH_QUALITY: CompressionProfileSpec(
        profile=CompressionProfile.HIGH_QUALITY,
        label="Alta qualidade",
        filename_suffix="alta-qualidade",
        extension="mp4",
        content_type="video/mp4",
        requires_video=True,
        max_height=1080,
        video_crf=22,
        video_preset="medium",
        audio_bitrate="160k",
    ),
    CompressionProfile.AUDIO_ONLY: CompressionProfileSpec(
        profile=CompressionProfile.AUDIO_ONLY,
        label="Somente áudio",
        filename_suffix="somente-audio",
        extension="m4a",
        content_type="audio/mp4",
        requires_video=False,
        max_height=None,
        video_crf=None,
        video_preset=None,
        audio_bitrate="128k",
    ),
}


def profile_spec(profile: CompressionProfile | str) -> CompressionProfileSpec:
    try:
        return PROFILE_SPECS[CompressionProfile(profile)]
    except ValueError as error:
        raise CompressionInputError(f"Perfil de compressão desconhecido: {profile}") from error


def compressed_filename(original_filename: str, profile: CompressionProfile | str) -> str:
    """Nome do novo arquivo: `reuniao.mov` → `reuniao-leve.mp4` (o original é preservado)."""
    spec = profile_spec(profile)
    stem = PurePath(original_filename).stem.strip() or "midia"
    suffix = f"-{spec.filename_suffix}.{spec.extension}"
    return f"{stem[: 255 - len(suffix)]}{suffix}"


def validate_compression_source(
    profile: CompressionProfile | str,
    *,
    status: str,
    has_audio: bool | None,
    video_codec: str | None,
) -> None:
    """Regras de elegibilidade da mídia de origem; lança `CompressionInputError`."""
    spec = profile_spec(profile)
    if status != "READY":
        raise CompressionInputError(f"Mídia indisponível para compressão (status: {status})")
    if spec.requires_video and not video_codec:
        raise CompressionInputError("A mídia não contém vídeo; use o perfil somente áudio")
    if not spec.requires_video and has_audio is not True:
        raise CompressionInputError("A mídia não contém áudio para extrair")


def progress_fraction(out_time_seconds: float, duration_seconds: float | None) -> float | None:
    """Fração concluída (0–1) a partir do `out_time` do FFmpeg; `None` sem duração."""
    if not duration_seconds or duration_seconds <= 0:
        return None
    return max(0.0, min(1.0, out_time_seconds / duration_seconds))
