from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast
from urllib.parse import quote, urlencode, urlsplit
from uuid import uuid4
from xml.etree import ElementTree

import httpx
from defusedxml import ElementTree as SafeElementTree


def attachment_disposition(filename: str) -> str:
    """Content-Disposition de download (RFC 6266), com fallback ASCII e nome UTF-8."""
    ascii_name = filename.encode("ascii", "replace").decode().replace('"', "").replace("?", "_")
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename, safe='')}"


class StorageError(RuntimeError):
    pass


# Partes de 50 MB, como no upload do navegador: o worker nunca carrega o arquivo inteiro.
SERVER_UPLOAD_PART_SIZE = 50 * 1024 * 1024


class ObjectStorage:
    def put_object(
        self,
        *,
        bucket: str,
        key: str,
        body: bytes,
        content_type: str,
    ) -> None:
        raise NotImplementedError

    def upload_file(self, *, bucket: str, key: str, path: Path, content_type: str) -> int:
        """Envia um arquivo local ao storage e devolve o tamanho em bytes."""
        body = path.read_bytes()
        self.put_object(bucket=bucket, key=key, body=body, content_type=content_type)
        return len(body)

    def create_multipart_upload(self, *, bucket: str, key: str, content_type: str) -> str:
        raise NotImplementedError

    def presign_part(self, *, bucket: str, key: str, upload_id: str, part_number: int) -> str:
        raise NotImplementedError

    def complete_multipart_upload(self, *, bucket: str, key: str, upload_id: str, parts: list[dict[str, object]]) -> None:
        raise NotImplementedError

    def abort_multipart_upload(self, *, bucket: str, key: str, upload_id: str) -> None:
        raise NotImplementedError

    def head_object(self, *, bucket: str, key: str) -> dict[str, object]:
        raise NotImplementedError

    def presign_object(
        self,
        *,
        bucket: str,
        key: str,
        expires_seconds: int = 900,
        download_filename: str | None = None,
    ) -> str:
        """URL assinada de leitura. Com `download_filename`, o storage responde como anexo."""
        raise NotImplementedError

    def delete_object(self, *, bucket: str, key: str) -> None:
        raise NotImplementedError

    def delete_prefix(self, *, bucket: str, prefix: str) -> int:
        raise NotImplementedError


class S3ObjectStorage(ObjectStorage):
    def __init__(
        self,
        *,
        endpoint: str,
        access_key: str,
        secret_key: str,
        region: str = "us-east-1",
        presign_expiry_seconds: int = 900,
        public_endpoint: str | None = None,
    ) -> None:
        self.endpoint = self._validated_endpoint(endpoint)
        # URLs assinadas entregues ao navegador usam o endereço público (ex.: Cloudflare
        # Tunnel); as chamadas da própria API continuam pela rede interna.
        self.public_endpoint = self._validated_endpoint(public_endpoint or endpoint)
        self.access_key = access_key
        self.secret_key = secret_key
        self.region = region
        self.presign_expiry_seconds = presign_expiry_seconds

    @staticmethod
    def _validated_endpoint(endpoint: str) -> str:
        parsed = urlsplit(endpoint)
        if (
            parsed.scheme not in {"http", "https"}
            or parsed.hostname is None
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Endpoint do storage deve ser uma URL HTTP(S) válida")
        try:
            _ = parsed.port
        except ValueError as error:
            raise ValueError("Endpoint do storage deve ser uma URL HTTP(S) válida") from error
        return endpoint.rstrip("/")

    def put_object(
        self,
        *,
        bucket: str,
        key: str,
        body: bytes,
        content_type: str,
    ) -> None:
        self._request(
            "PUT",
            bucket,
            key,
            headers={"Content-Type": content_type},
            body=body,
        )

    def upload_file(self, *, bucket: str, key: str, path: Path, content_type: str) -> int:
        size = path.stat().st_size
        if size <= SERVER_UPLOAD_PART_SIZE:
            self.put_object(bucket=bucket, key=key, body=path.read_bytes(), content_type=content_type)
            return size
        # Acima de uma parte, multipart (o PUT simples do S3 vai só até 5 GB).
        upload_id = self.create_multipart_upload(bucket=bucket, key=key, content_type=content_type)
        parts: list[dict[str, object]] = []
        try:
            with path.open("rb") as source:
                part_number = 1
                while chunk := source.read(SERVER_UPLOAD_PART_SIZE):
                    headers = cast(
                        dict[str, str],
                        self._request(
                            "PUT",
                            bucket,
                            key,
                            query={"partNumber": str(part_number), "uploadId": upload_id},
                            body=chunk,
                            return_headers=True,
                        ),
                    )
                    etag = next(
                        (value for name, value in headers.items() if name.lower() == "etag"),
                        None,
                    )
                    if not etag:
                        raise StorageError("S3 não retornou o ETag da parte")
                    parts.append({"part_number": part_number, "etag": etag})
                    part_number += 1
            self.complete_multipart_upload(
                bucket=bucket, key=key, upload_id=upload_id, parts=parts
            )
        except Exception:
            try:
                self.abort_multipart_upload(bucket=bucket, key=key, upload_id=upload_id)
            except StorageError:
                pass
            raise
        return size

    def create_multipart_upload(self, *, bucket: str, key: str, content_type: str) -> str:
        response = cast(
            bytes,
            self._request(
                "POST",
                bucket,
                key,
                query={"uploads": ""},
                headers={"Content-Type": content_type},
            ),
        )
        root = SafeElementTree.fromstring(response)
        upload_id = root.findtext("{*}UploadId")
        if not upload_id:
            raise StorageError("S3 não retornou upload_id")
        return upload_id

    def presign_part(self, *, bucket: str, key: str, upload_id: str, part_number: int) -> str:
        query = {"partNumber": str(part_number), "uploadId": upload_id}
        return self._presigned_url("PUT", bucket, key, query)

    def complete_multipart_upload(
        self, *, bucket: str, key: str, upload_id: str, parts: list[dict[str, object]]
    ) -> None:
        payload = ElementTree.Element("CompleteMultipartUpload")
        for part in sorted(parts, key=lambda item: int(str(item["part_number"]))):
            node = ElementTree.SubElement(payload, "Part")
            ElementTree.SubElement(node, "PartNumber").text = str(part["part_number"])
            ElementTree.SubElement(node, "ETag").text = str(part["etag"])
        self._request(
            "POST",
            bucket,
            key,
            query={"uploadId": upload_id},
            headers={"Content-Type": "application/xml"},
            body=ElementTree.tostring(payload, encoding="utf-8"),
        )

    def abort_multipart_upload(self, *, bucket: str, key: str, upload_id: str) -> None:
        self._request("DELETE", bucket, key, query={"uploadId": upload_id})

    def head_object(self, *, bucket: str, key: str) -> dict[str, object]:
        headers = cast(dict[str, str], self._request("HEAD", bucket, key, return_headers=True))
        content_length = next(
            (
                value
                for name, value in headers.items()
                if name.lower() == "content-length"
            ),
            "0",
        )
        return {"content_length": int(content_length)}

    def presign_object(
        self,
        *,
        bucket: str,
        key: str,
        expires_seconds: int = 900,
        download_filename: str | None = None,
    ) -> str:
        query: dict[str, str] = {}
        if download_filename:
            # Link de outra origem ignora o atributo `download` do navegador; o próprio S3
            # precisa devolver o arquivo como anexo.
            query["response-content-disposition"] = attachment_disposition(download_filename)
        previous_expiry = self.presign_expiry_seconds
        self.presign_expiry_seconds = expires_seconds
        try:
            return self._presigned_url("GET", bucket, key, query)
        finally:
            self.presign_expiry_seconds = previous_expiry

    def delete_object(self, *, bucket: str, key: str) -> None:
        self._request("DELETE", bucket, key)

    def delete_prefix(self, *, bucket: str, prefix: str) -> int:
        query = {"list-type": "2", "prefix": prefix}
        response = cast(bytes, self._request("GET", bucket, "", query=query))
        root = SafeElementTree.fromstring(response)
        keys = [
            node.text
            for node in root.findall(".//{*}Contents/{*}Key")
            if node.text
        ]
        for key in keys:
            self.delete_object(bucket=bucket, key=key)
        return len(keys)

    def _presigned_url(
        self, method: str, bucket: str, key: str, query: dict[str, str]
    ) -> str:
        now = datetime.now(UTC)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date = now.strftime("%Y%m%d")
        credential_scope = f"{date}/{self.region}/s3/aws4_request"
        path = f"/{quote(bucket)}/{quote(key, safe='/')}"
        params = {
            **query,
            "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
            "X-Amz-Credential": f"{self.access_key}/{credential_scope}",
            "X-Amz-Date": amz_date,
            "X-Amz-Expires": str(self.presign_expiry_seconds),
            "X-Amz-SignedHeaders": "host",
        }
        # SigV4 exige codificação RFC 3986 (espaço vira %20, não "+").
        canonical_query = urlencode(sorted(params.items()), quote_via=quote, safe="-_.~")
        canonical_request = "\n".join(
            [
                method,
                path,
                canonical_query,
                f"host:{self._host(self.public_endpoint)}\n",
                "host",
                "UNSIGNED-PAYLOAD",
            ]
        )
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                credential_scope,
                hashlib.sha256(canonical_request.encode()).hexdigest(),
            ]
        )
        signature = hmac.new(
            self._signing_key(date),
            string_to_sign.encode(),
            hashlib.sha256,
        ).hexdigest()
        return f"{self.public_endpoint}{path}?{canonical_query}&X-Amz-Signature={signature}"

    def _request(
        self,
        method: str,
        bucket: str,
        key: str,
        *,
        query: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        body: bytes | None = None,
        return_headers: bool = False,
    ) -> bytes | dict[str, str]:
        now = datetime.now(UTC)
        path = f"/{quote(bucket)}/{quote(key, safe='/')}"
        request_headers = {"Host": self._host(), "x-amz-content-sha256": hashlib.sha256(body or b"").hexdigest()}
        request_headers["x-amz-date"] = now.strftime("%Y%m%dT%H%M%SZ")
        request_headers.update(headers or {})
        date = now.strftime("%Y%m%d")
        credential_scope = f"{date}/{self.region}/s3/aws4_request"
        canonical_headers = "".join(
            f"{name.lower()}:{' '.join(value.strip().split())}\n"
            for name, value in sorted(request_headers.items(), key=lambda item: item[0].lower())
        )
        signed_headers = ";".join(
            name.lower() for name, _ in sorted(request_headers.items(), key=lambda item: item[0].lower())
        )
        canonical_query = urlencode(sorted((query or {}).items()))
        canonical_request = "\n".join(
            [
                method,
                path,
                canonical_query,
                canonical_headers,
                signed_headers,
                request_headers["x-amz-content-sha256"],
            ]
        )
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                request_headers["x-amz-date"],
                credential_scope,
                hashlib.sha256(canonical_request.encode()).hexdigest(),
            ]
        )
        signature = hmac.new(
            self._signing_key(date), string_to_sign.encode(), hashlib.sha256
        ).hexdigest()
        request_headers["Authorization"] = (
            f"AWS4-HMAC-SHA256 Credential={self.access_key}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        request_url = f"{self.endpoint}{path}" + (
            f"?{urlencode(query or {})}" if query else ""
        )
        try:
            response = httpx.request(
                method,
                request_url,
                content=body,
                headers=request_headers,
                timeout=60.0,
            )
            response.raise_for_status()
            if return_headers:
                return dict(response.headers.items())
            return response.content
        except httpx.HTTPStatusError as error:
            # O corpo XML do S3 traz o motivo real (AccessDenied, SignatureDoesNotMatch,
            # InvalidAccessKeyId, NoSuchBucket...); sem ele, todo 403 parece igual.
            status = error.response.status_code
            detail = str(status)
            try:
                root = SafeElementTree.fromstring(error.response.content)
                code = root.findtext("{*}Code") or root.findtext("Code")
                message = root.findtext("{*}Message") or root.findtext("Message")
                if code:
                    detail = f"{status} {code}: {message}"
            except Exception:
                pass
            raise StorageError(f"Falha na operação S3 ({detail})") from error
        except Exception as error:
            raise StorageError("Falha na operação S3") from error

    def _host(self, endpoint: str | None = None) -> str:
        return (endpoint or self.endpoint).split("://", 1)[1]

    def _signing_key(self, date: str) -> bytes:
        date_key = hmac.new(f"AWS4{self.secret_key}".encode(), date.encode(), hashlib.sha256).digest()
        region_key = hmac.new(date_key, self.region.encode(), hashlib.sha256).digest()
        service_key = hmac.new(region_key, b"s3", hashlib.sha256).digest()
        return hmac.new(service_key, b"aws4_request", hashlib.sha256).digest()


@dataclass(slots=True)
class _Upload:
    bucket: str
    key: str
    content_type: str
    created_at: datetime


@dataclass(slots=True)
class InMemoryObjectStorage(ObjectStorage):
    uploads: dict[str, _Upload] = field(default_factory=dict)
    objects: dict[tuple[str, str], dict[str, object]] = field(default_factory=dict)

    def put_object(
        self,
        *,
        bucket: str,
        key: str,
        body: bytes,
        content_type: str,
    ) -> None:
        self.objects[(bucket, key)] = {
            "body": body,
            "content_type": content_type,
            "content_length": len(body),
        }

    def create_multipart_upload(self, *, bucket: str, key: str, content_type: str) -> str:
        upload_id = str(uuid4())
        self.uploads[upload_id] = _Upload(
            bucket=bucket,
            key=key,
            content_type=content_type,
            created_at=datetime.now(UTC),
        )
        return upload_id

    def presign_part(self, *, bucket: str, key: str, upload_id: str, part_number: int) -> str:
        upload = self.uploads.get(upload_id)
        if upload is None or (upload.bucket, upload.key) != (bucket, key):
            raise StorageError("Upload multipart inexistente")
        return f"memory://{bucket}/{key}?uploadId={upload_id}&partNumber={part_number}"

    def complete_multipart_upload(
        self, *, bucket: str, key: str, upload_id: str, parts: list[dict[str, object]]
    ) -> None:
        if upload_id not in self.uploads:
            raise StorageError("Upload multipart inexistente")
        self.objects[(bucket, key)] = {"parts": parts, "content_type": self.uploads[upload_id].content_type}
        del self.uploads[upload_id]

    def abort_multipart_upload(self, *, bucket: str, key: str, upload_id: str) -> None:
        upload = self.uploads.get(upload_id)
        if upload is None or (upload.bucket, upload.key) != (bucket, key):
            raise StorageError("Upload multipart inexistente")
        del self.uploads[upload_id]

    def head_object(self, *, bucket: str, key: str) -> dict[str, object]:
        try:
            return self.objects[(bucket, key)]
        except KeyError as error:
            raise StorageError("Objeto não encontrado") from error

    def presign_object(
        self,
        *,
        bucket: str,
        key: str,
        expires_seconds: int = 900,
        download_filename: str | None = None,
    ) -> str:
        if (bucket, key) not in self.objects:
            raise StorageError("Objeto não encontrado")
        expires_at = datetime.now(UTC) + timedelta(seconds=expires_seconds)
        return f"memory://{bucket}/{key}?expires={expires_at.isoformat()}"

    def delete_object(self, *, bucket: str, key: str) -> None:
        self.objects.pop((bucket, key), None)

    def delete_prefix(self, *, bucket: str, prefix: str) -> int:
        keys = [
            (stored_bucket, key)
            for stored_bucket, key in self.objects
            if stored_bucket == bucket and key.startswith(prefix)
        ]
        for key in keys:
            del self.objects[key]
        return len(keys)

    def cleanup_expired(self, *, older_than: timedelta) -> int:
        cutoff = datetime.now(UTC) - older_than
        expired = [upload_id for upload_id, upload in self.uploads.items() if upload.created_at < cutoff]
        for upload_id in expired:
            del self.uploads[upload_id]
        return len(expired)
