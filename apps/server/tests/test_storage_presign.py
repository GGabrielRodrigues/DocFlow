from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from defusedxml.common import DefusedXmlException

from docflow.core.config import Settings
from docflow.infra.storage import S3ObjectStorage, StorageError, attachment_disposition


def _storage() -> S3ObjectStorage:
    return S3ObjectStorage(endpoint="http://localhost:9000", access_key="key", secret_key="secret")


def test_download_url_asks_storage_to_answer_as_attachment() -> None:
    url = _storage().presign_object(
        bucket="media-raw", key="inst/media/arquivo.mp4", download_filename="Reunião 01.mp4"
    )

    query = parse_qs(urlparse(url).query)
    assert query["response-content-disposition"] == [
        "attachment; filename=\"Reuni_o 01.mp4\"; filename*=UTF-8''Reuni%C3%A3o%2001.mp4"
    ]
    # SigV4 usa RFC 3986: espaço como %20; "+" quebraria a assinatura no S3.
    assert "+" not in urlparse(url).query
    assert "X-Amz-Signature=" in url


def test_preview_url_has_no_content_disposition() -> None:
    url = _storage().presign_object(bucket="media-raw", key="inst/media/arquivo.mp4")

    assert "response-content-disposition" not in url


def test_attachment_disposition_strips_quotes_from_ascii_fallback() -> None:
    assert attachment_disposition('a"b.mp3').startswith('attachment; filename="ab.mp3"')


def test_presigned_urls_use_public_endpoint_while_api_calls_stay_internal() -> None:
    storage = S3ObjectStorage(
        endpoint="http://silo:9000",
        public_endpoint="https://s3.exemplo.org/",
        access_key="key",
        secret_key="secret",
    )

    url = storage.presign_part(bucket="media-raw", key="a/b.mp4", upload_id="u1", part_number=1)

    assert url.startswith("https://s3.exemplo.org/media-raw/a/b.mp4?")
    assert storage._host() == "silo:9000"


def test_public_endpoint_is_read_from_root_env_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("S3_PUBLIC_ENDPOINT", "https://s3.exemplo.org")

    assert Settings().storage_public_endpoint == "https://s3.exemplo.org"


@pytest.mark.parametrize("endpoint", ["file:///tmp/storage", "ftp://s3.example.org"])
def test_storage_endpoint_rejects_non_http_schemes(endpoint: str) -> None:
    with pytest.raises(ValueError, match="HTTP\\(S\\)"):
        S3ObjectStorage(endpoint=endpoint, access_key="key", secret_key="secret")


def test_storage_rejects_xml_entities_from_remote_responses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    storage = _storage()
    monkeypatch.setattr(
        storage,
        "_request",
        lambda *args, **kwargs: (
            b'<!DOCTYPE upload [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
            b"<UploadId>&xxe;</UploadId>"
        ),
    )

    with pytest.raises(DefusedXmlException):
        storage.create_multipart_upload(
            bucket="media-raw",
            key="tenant/media.mp4",
            content_type="video/mp4",
        )


def _fake_s3_response(status: int, body: bytes):
    def fake_request(method: str, url: str, **_: object) -> httpx.Response:
        return httpx.Response(status, content=body, request=httpx.Request(method, url))

    return fake_request


def test_storage_error_carries_s3_error_code(monkeypatch: pytest.MonkeyPatch) -> None:
    body = (
        b'<?xml version="1.0" encoding="UTF-8"?><Error><Code>SignatureDoesNotMatch</Code>'
        b"<Message>The request signature we calculated does not match.</Message></Error>"
    )
    monkeypatch.setattr(httpx, "request", _fake_s3_response(403, body))

    with pytest.raises(StorageError) as error:
        _storage().create_multipart_upload(
            bucket="media-raw", key="inst/media/video.mp4", content_type="video/mp4"
        )

    assert "403 SignatureDoesNotMatch" in str(error.value)
    assert "does not match" in str(error.value)


def test_storage_error_keeps_status_when_body_is_not_xml(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "request", _fake_s3_response(502, b"Bad Gateway"))

    with pytest.raises(StorageError, match=r"Falha na operação S3 \(502\)"):
        _storage().head_object(bucket="media-raw", key="inst/media/video.mp4")
