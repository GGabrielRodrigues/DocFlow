from pathlib import Path
from typing import cast
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from docflow.api.routers.auth import get_current_user
from docflow.core.config import Settings
from docflow.domain.transcription import TranscriptEditImmutableError
from docflow.infra.database.models import (
    AuditLogModel,
    InstitutionModel,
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
