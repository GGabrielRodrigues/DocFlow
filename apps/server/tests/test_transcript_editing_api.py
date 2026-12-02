from io import BytesIO
from pathlib import Path
from typing import cast
from uuid import uuid4

import pytest
from docx import Document
from fastapi import FastAPI
from fastapi.testclient import TestClient

from docflow.api.routers.auth import get_current_user
from docflow.core.celery import create_celery_app
from docflow.core.config import Settings
from docflow.domain.transcription import TranscriptEditImmutableError
from docflow.infra.database.models import (
    AuditLogModel,
    InstitutionModel,
    JobModel,
    MediaModel,
    SpeakerModel,
    TranscriptEditModel,
    TranscriptModel,
    TranscriptSegmentModel,
    UserModel,
)
from docflow.infra.database.session import create_session_factory
from docflow.main import create_app


def _client_with_transcript(
    tmp_path: Path,
) -> tuple[TestClient, str, str, str, str, str]:
    institution_id = str(uuid4())
    user_id = str(uuid4())
    media_id = str(uuid4())
    transcript_id = str(uuid4())
    speaker_a_id = str(uuid4())
    speaker_b_id = str(uuid4())
    segment_id = str(uuid4())
    database_path = (tmp_path / "transcript.db").resolve().as_posix()
    settings = Settings(database_url=f"sqlite:///{database_path}")
    app = create_app(settings)
    factory = create_session_factory(settings)
    user = UserModel(
        id=user_id,
        institution_id=institution_id,
        name="Editora",
        email="editora@example.com",
        password_hash="test",
        role="EMPLOYEE",
        status="ACTIVE",
    )
    app.dependency_overrides[get_current_user] = lambda: user

    with factory() as db:
        db.add(
            InstitutionModel(
                id=institution_id,
                name="Instituição",
                institution_type="SCHOOL",
                cnpj="11222333000181",
                email="instituicao@example.com",
                ai_processing_enabled=True,
            )
        )
        db.flush()
        db.add(user)
        db.add(
            MediaModel(
                id=media_id,
                institution_id=institution_id,
                author_id=user_id,
                original_filename="reuniao.mp4",
                content_type="video/mp4",
                size_bytes=100,
                declared_duration_seconds=10,
                storage_bucket="media-raw",
                storage_key=f"{institution_id}/{media_id}/reuniao.mp4",
                multipart_upload_id="upload-id",
                status="READY",
            )
        )
        db.add(
            TranscriptModel(
                id=transcript_id,
                institution_id=institution_id,
                media_id=media_id,
                language="pt-BR",
                version=1,
            )
        )
        db.add_all(
            [
                SpeakerModel(
                    id=speaker_a_id,
                    institution_id=institution_id,
                    transcript_id=transcript_id,
                    name="Falante 1",
                ),
                SpeakerModel(
                    id=speaker_b_id,
                    institution_id=institution_id,
                    transcript_id=transcript_id,
                    name="Falante 2",
                ),
                TranscriptSegmentModel(
                    id=segment_id,
                    institution_id=institution_id,
                    transcript_id=transcript_id,
                    speaker_id=speaker_a_id,
                    start_ms=100,
                    end_ms=900,
                    text="Texto original",
                    confidence=0.9,
                ),
                TranscriptSegmentModel(
                    id=str(uuid4()),
                    institution_id=institution_id,
                    transcript_id=transcript_id,
                    speaker_id=speaker_a_id,
                    start_ms=1000,
                    end_ms=1500,
                    text="Outro trecho",
                    confidence=0.8,
                ),
            ]
        )
        db.commit()
    return TestClient(app), transcript_id, segment_id, speaker_a_id, speaker_b_id, institution_id


def test_segment_speaker_edits_merge_version_and_audit(tmp_path: Path) -> None:
    client, transcript_id, segment_id, speaker_a_id, speaker_b_id, institution_id = (
        _client_with_transcript(tmp_path)
    )
    segment_url = f"/api/v1/transcripts/{transcript_id}/segments/{segment_id}"

    edited = client.patch(segment_url, json={"text": "Texto corrigido"})
    assert edited.status_code == 200
    assert edited.json()["text"] == "Texto corrigido"
    assert edited.json()["speaker"]["name"] == "Falante 1"

    reassigned = client.patch(segment_url, json={"speaker_id": speaker_b_id})
    assert reassigned.status_code == 200
    assert reassigned.json()["speaker"]["name"] == "Falante 2"

    renamed = client.patch(
        f"/api/v1/transcripts/{transcript_id}/speakers/{speaker_b_id}",
        json={"name": "Marina"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Marina"
    assert client.get(f"/api/v1/transcripts/{transcript_id}/segments").json()["items"][0][
        "speaker"
    ]["name"] == "Marina"

    merged = client.post(
        f"/api/v1/transcripts/{transcript_id}/speakers/{speaker_a_id}/merge",
        json={"target_speaker_id": speaker_b_id},
    )
    assert merged.status_code == 200

    segments = client.get(f"/api/v1/transcripts/{transcript_id}/segments").json()["items"]
    assert all(item["speaker_id"] == speaker_b_id for item in segments)
    assert all(item["speaker"]["name"] == "Marina" for item in segments)

    history = client.get(f"/api/v1/transcripts/{transcript_id}/edits")
    assert history.status_code == 200
    assert history.json()["current_version"] == 5
    assert [item["version"] for item in history.json()["items"]] == [5, 4, 3, 2]

    database_path = (tmp_path / "transcript.db").resolve().as_posix()
    settings = Settings(database_url=f"sqlite:///{database_path}")
    factory = create_session_factory(settings)
    with factory() as db:
        audits = list(
            db.query(AuditLogModel)
            .filter(
                AuditLogModel.institution_id == institution_id,
                AuditLogModel.resource_type == "transcript",
            )
            .all()
        )
        edits = list(
            db.query(TranscriptEditModel)
            .filter(TranscriptEditModel.transcript_id == transcript_id)
            .all()
        )
    assert len(audits) == 4
    assert len(edits) == 4
    with factory() as db:
        edit = db.query(TranscriptEditModel).first()
        assert edit is not None
        edit.action = "edited"
        with pytest.raises(TranscriptEditImmutableError):
            db.flush()


def test_transcript_edit_rejects_empty_text_and_other_transcript_speaker(
    tmp_path: Path,
) -> None:
    client, transcript_id, segment_id, _, _, _ = _client_with_transcript(tmp_path)
    empty_text = client.patch(
        f"/api/v1/transcripts/{transcript_id}/segments/{segment_id}",
        json={"text": "   "},
    )
    assert empty_text.status_code == 422

    other_transcript_speaker = str(uuid4())
    invalid_assignment = client.patch(
        f"/api/v1/transcripts/{transcript_id}/segments/{segment_id}",
        json={"speaker_id": other_transcript_speaker},
    )
    assert invalid_assignment.status_code == 404

    missing_transcript = client.get(f"/api/v1/transcripts/{uuid4()}")
    assert missing_transcript.status_code == 404

    app = cast(FastAPI, client.app)
    app.dependency_overrides[get_current_user] = lambda: UserModel(
        id=str(uuid4()),
        institution_id=str(uuid4()),
        name="Outro tenant",
        email="outro@example.com",
        password_hash="test",
        role="EMPLOYEE",
        status="ACTIVE",
    )
    cross_tenant = client.get(f"/api/v1/transcripts/{transcript_id}")
    assert cross_tenant.status_code == 404


def test_merge_speakers_requires_distinct_active_speakers(tmp_path: Path) -> None:
    client, transcript_id, _, speaker_a_id, speaker_b_id, _ = _client_with_transcript(tmp_path)
    same_speaker = client.post(
        f"/api/v1/transcripts/{transcript_id}/speakers/{speaker_a_id}/merge",
        json={"target_speaker_id": speaker_a_id},
    )
    assert same_speaker.status_code == 422

    merge = client.post(
        f"/api/v1/transcripts/{transcript_id}/speakers/{speaker_a_id}/merge",
        json={"target_speaker_id": speaker_b_id},
    )
    assert merge.status_code == 200
    second_merge = client.patch(
        f"/api/v1/transcripts/{transcript_id}/speakers/{speaker_a_id}",
        json={"name": "Renomeado após merge"},
    )
    assert second_merge.status_code == 409


def test_transcript_segment_lookup_pagination_and_exports(tmp_path: Path) -> None:
    client, transcript_id, segment_id, _, _, _ = _client_with_transcript(tmp_path)

    segment = client.get(
        f"/api/v1/transcripts/{transcript_id}/segments/{segment_id}"
    )
    assert segment.status_code == 200
    assert segment.json()["text"] == "Texto original"

    first_page = client.get(
        f"/api/v1/transcripts/{transcript_id}/segments",
        params={"page": 1, "page_size": 1},
    )
    second_page = client.get(
        f"/api/v1/transcripts/{transcript_id}/segments",
        params={"page": 2, "page_size": 1},
    )
    assert first_page.json()["total_pages"] == 2
    assert first_page.json()["items"][0]["id"] != second_page.json()["items"][0]["id"]

    text_export = client.get(f"/api/v1/transcripts/{transcript_id}/export?format=txt")
    assert text_export.status_code == 200
    assert "[00:00:00.100 - 00:00:00.900] Falante 1: Texto original" in text_export.text

    srt_export = client.get(f"/api/v1/transcripts/{transcript_id}/export?format=srt")
    assert "00:00:00,100 --> 00:00:00,900" in srt_export.text
    assert "Falante 1: Texto original" in srt_export.text

    vtt_export = client.get(f"/api/v1/transcripts/{transcript_id}/export?format=vtt")
    assert vtt_export.text.startswith("WEBVTT\n\n")
    assert "00:00:00.100 --> 00:00:00.900" in vtt_export.text

    docx_export = client.get(f"/api/v1/transcripts/{transcript_id}/export?format=docx")
    assert docx_export.status_code == 200
    document = Document(BytesIO(docx_export.content))
    assert "Falante 1: Texto original" in "\n".join(
        paragraph.text for paragraph in document.paragraphs
    )


def test_transcription_request_persists_options_and_is_idempotent(tmp_path: Path) -> None:
    institution_id = str(uuid4())
    user_id = str(uuid4())
    media_id = str(uuid4())
    media_without_speaker_hint_id = str(uuid4())
    database_path = (tmp_path / "transcription-request.db").resolve().as_posix()
    settings = Settings(
        database_url=f"sqlite:///{database_path}",
        celery_task_always_eager=True,
        celery_broker_url="memory://",
        celery_result_backend="cache+memory://",
    )
    app = create_app(settings, celery_app=create_celery_app(settings))
    user = UserModel(
        id=user_id,
        institution_id=institution_id,
        name="Solicitante",
        email="solicitante@example.com",
        password_hash="test",
        role="EMPLOYEE",
        status="ACTIVE",
    )
    app.dependency_overrides[get_current_user] = lambda: user
    factory = create_session_factory(settings)
    with factory() as db:
        db.add(
            InstitutionModel(
                id=institution_id,
                name="Instituição",
                institution_type="SCHOOL",
                cnpj="11222333000181",
                email="instituicao@example.com",
                ai_processing_enabled=True,
            )
        )
        db.flush()
        db.add(user)
        db.add(
            MediaModel(
                id=media_id,
                institution_id=institution_id,
                author_id=user_id,
                original_filename="reuniao.mp4",
                content_type="video/mp4",
                size_bytes=100,
                declared_duration_seconds=10,
                storage_bucket="media-raw",
                storage_key=f"{institution_id}/{media_id}/reuniao.mp4",
                multipart_upload_id="upload-id",
                has_audio=True,
                status="READY",
            )
        )
        db.add(
            MediaModel(
                id=media_without_speaker_hint_id,
                institution_id=institution_id,
                author_id=user_id,
                original_filename="entrevista.mp3",
                content_type="audio/mpeg",
                size_bytes=100,
                declared_duration_seconds=10,
                storage_bucket="media-raw",
                storage_key=(
                    f"{institution_id}/{media_without_speaker_hint_id}/entrevista.mp3"
                ),
                multipart_upload_id="upload-id-2",
                has_audio=True,
                status="READY",
            )
        )
        db.commit()

    client = TestClient(app)
    request_url = f"/api/v1/media/{media_id}/transcribe"
    headers = {"Idempotency-Key": "transcription-request-1"}
    request_body = {"language": "en-US", "expected_speakers": 2}
    created = client.post(request_url, headers=headers, json=request_body)
    assert created.status_code == 202
    assert created.json()["type"] == "TRANSCRIPTION"
    assert created.json()["resource_id"] == media_id

    repeated = client.post(request_url, headers=headers, json=request_body)
    assert repeated.status_code == 202
    assert repeated.json()["id"] == created.json()["id"]

    conflicting = client.post(
        request_url,
        headers=headers,
        json={"language": "en-US", "expected_speakers": 3},
    )
    assert conflicting.status_code == 409

    with factory() as db:
        job = db.get(JobModel, created.json()["id"])
        assert job is not None
        assert job.payload == {"language": "en-US", "expected_speakers": 2}

    default_request = client.post(
        f"/api/v1/media/{media_without_speaker_hint_id}/transcribe",
        json={},
    )
    assert default_request.status_code == 202
    with factory() as db:
        default_job = db.get(JobModel, default_request.json()["id"])
        assert default_job is not None
        assert default_job.payload == {
            "language": "pt-BR",
            "expected_speakers": None,
        }
        media_without_speaker_hint = db.get(MediaModel, media_without_speaker_hint_id)
        assert media_without_speaker_hint is not None
        media_without_speaker_hint.has_audio = False
        db.commit()

    media_without_audio = client.post(
        f"/api/v1/media/{media_without_speaker_hint_id}/transcribe",
        json={},
    )
    assert media_without_audio.status_code == 422
    assert "não contém áudio" in media_without_audio.json()["detail"]

    invalid_hint = client.post(
        f"/api/v1/media/{media_without_speaker_hint_id}/transcribe",
        json={"expected_speakers": 0},
    )
    assert invalid_hint.status_code == 422

    unauthorized_user = UserModel(
        id=str(uuid4()),
        institution_id=institution_id,
        name="Sem acesso",
        email="sem-acesso@example.com",
        password_hash="test",
        role="EMPLOYEE",
        status="ACTIVE",
    )
    app.dependency_overrides[get_current_user] = lambda: unauthorized_user
    unauthorized = client.post(request_url, json=request_body)
    assert unauthorized.status_code == 403

    app.dependency_overrides[get_current_user] = lambda: user
    with factory() as db:
        media = db.get(MediaModel, media_id)
        assert media is not None
        media.status = "PROCESSING"
        db.commit()
    unavailable = client.post(request_url, json=request_body)
    assert unavailable.status_code == 409
