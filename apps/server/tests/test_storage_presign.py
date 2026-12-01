from urllib.parse import parse_qs, urlparse

from docflow.infra.storage import S3ObjectStorage, attachment_disposition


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
