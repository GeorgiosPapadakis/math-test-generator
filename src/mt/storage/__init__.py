"""Object storage (architecture section 3, frozen interface MT-I5).

`ObjectStore` is one bucket with four key-only methods. Bucket creation, readiness
and prefix download are separate functions in `mt.storage.s3`, outside the protocol.
"""

from typing import Protocol

from mt.storage.s3 import (
    BUCKETS,
    S3ObjectStore,
    S3Settings,
    StorageError,
    download_prefix,
    ensure_buckets,
    s3_client,
    wait_ready,
)


class ObjectStore(Protocol):
    def put(self, key: str, data: bytes, content_type: str | None = None) -> None: ...

    def get(self, key: str) -> bytes: ...

    def exists(self, key: str) -> bool: ...

    def presign_get(self, key: str, expires_s: int = 3600) -> str: ...


__all__ = [
    "BUCKETS",
    "ObjectStore",
    "S3ObjectStore",
    "S3Settings",
    "StorageError",
    "download_prefix",
    "ensure_buckets",
    "s3_client",
    "wait_ready",
]
