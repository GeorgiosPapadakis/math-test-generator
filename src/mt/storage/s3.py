"""S3 implementation of `ObjectStore` (MT-I5) for SeaweedFS, plus bucket and readiness helpers.

Settings come from the environment. The defaults match `infra/compose/compose.yaml`:

    MT_S3_ENDPOINT     default http://127.0.0.1:<MT_S3_PORT or 8333>
    MT_S3_ACCESS_KEY   default mt-dev-only
    MT_S3_SECRET_KEY   default mt-dev-only-secret
    MT_S3_REGION       default us-east-1
"""

import os
import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

BUCKETS = ("assets", "bank-source", "generations")
_NOT_FOUND = frozenset({"404", "NoSuchKey", "NotFound"})
_AUTH_ERRORS = frozenset({"InvalidAccessKeyId", "SignatureDoesNotMatch", "AccessDenied"})


class StorageError(Exception):
    """The object store is unreachable, refuses access, or holds an unsafe key."""


@dataclass(frozen=True)
class S3Settings:
    endpoint_url: str
    access_key: str
    secret_key: str
    region: str = "us-east-1"

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "S3Settings":
        port = env.get("MT_S3_PORT", "8333")
        return cls(
            endpoint_url=env.get("MT_S3_ENDPOINT", f"http://127.0.0.1:{port}"),
            access_key=env.get("MT_S3_ACCESS_KEY", "mt-dev-only"),
            secret_key=env.get("MT_S3_SECRET_KEY", "mt-dev-only-secret"),
            region=env.get("MT_S3_REGION", "us-east-1"),
        )


def s3_client(settings: S3Settings) -> "S3Client":
    return boto3.client(
        "s3",
        endpoint_url=settings.endpoint_url,
        aws_access_key_id=settings.access_key,
        aws_secret_access_key=settings.secret_key,
        region_name=settings.region,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


class S3ObjectStore:
    """One bucket. Keys are object keys such as `items/<item_id>/fig.png` (MT-D28)."""

    def __init__(self, client: "S3Client", bucket: str) -> None:
        self.client = client
        self.bucket = bucket

    def put(self, key: str, data: bytes, content_type: str | None = None) -> None:
        if content_type is None:
            self.client.put_object(Bucket=self.bucket, Key=key, Body=data)
        else:
            self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)

    def get(self, key: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            if _error_code(exc) in _NOT_FOUND:
                return False
            raise
        return True

    def presign_get(self, key: str, expires_s: int = 3600) -> str:
        return self.client.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=expires_s
        )


def ensure_buckets(client: "S3Client", names: Iterable[str] = BUCKETS) -> list[str]:
    """Create the buckets that are missing. Return the names created."""
    existing = {b["Name"] for b in client.list_buckets().get("Buckets", []) if "Name" in b}
    created = [n for n in names if n not in existing]
    for name in created:
        client.create_bucket(Bucket=name)
    return created


def wait_ready(client: "S3Client", timeout_s: float = 30.0, interval_s: float = 0.5) -> None:
    """Wait until an authenticated `list_buckets` succeeds. Fail at once on an auth error."""
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            client.list_buckets()
            return
        except ClientError as exc:
            if _error_code(exc) in _AUTH_ERRORS:
                raise StorageError(f"S3 refused the credentials: {exc}") from exc
            last: Exception = exc
        except BotoCoreError as exc:
            last = exc
        if time.monotonic() >= deadline:
            raise StorageError(f"S3 not ready after {timeout_s}s: {last}") from last
        time.sleep(interval_s)


def download_prefix(client: "S3Client", bucket: str, prefix: str, dest: Path) -> int:
    """Copy every object under `prefix` into `dest`, keeping the relative paths.

    Used by `mt import-bank s3://...`. A key whose relative path is absolute or has
    `.` or `..` parts raises StorageError before anything is written. Return the
    number of files written.
    """
    if prefix and not prefix.endswith("/"):
        prefix += "/"
    keys: list[tuple[str, PurePosixPath]] = []
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if key.endswith("/"):
                continue  # folder marker
            # Check the raw parts: PurePosixPath drops "." and "" parts while parsing.
            parts = key[len(prefix) :].split("/")
            if "\\" in key or any(p in {"", ".", ".."} for p in parts):
                raise StorageError(f"s3://{bucket}/{key}: unsafe key")
            keys.append((key, PurePosixPath(*parts)))
    for key, rel in keys:
        target = dest.joinpath(*rel.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(client.get_object(Bucket=bucket, Key=key)["Body"].read())
    return len(keys)


def _error_code(exc: ClientError) -> str:
    return str(exc.response.get("Error", {}).get("Code", ""))
