"""`mt.storage`: S3ObjectStore against SeaweedFS (integration) and the pure helpers."""

import urllib.error
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError

from mt.storage import (
    BUCKETS,
    ObjectStore,
    S3ObjectStore,
    S3Settings,
    StorageError,
    download_prefix,
    ensure_buckets,
    s3_client,
    wait_ready,
)
from tests.conftest import empty_and_delete_bucket

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client


# --- settings (no services) -------------------------------------------------------


def test_settings_defaults_match_compose() -> None:
    s = S3Settings.from_env({})
    assert s == S3Settings("http://127.0.0.1:8333", "mt-dev-only", "mt-dev-only-secret")


def test_settings_from_env() -> None:
    env = {
        "MT_S3_PORT": "9000",
        "MT_S3_ACCESS_KEY": "a",
        "MT_S3_SECRET_KEY": "b",
        "MT_S3_REGION": "eu-central-1",
    }
    assert S3Settings.from_env(env) == S3Settings("http://127.0.0.1:9000", "a", "b", "eu-central-1")
    assert S3Settings.from_env({"MT_S3_ENDPOINT": "http://s3:1"}).endpoint_url == "http://s3:1"


def test_wait_ready_times_out_when_nothing_listens() -> None:
    client = s3_client(S3Settings("http://127.0.0.1:1", "a", "b"))
    with pytest.raises(StorageError, match="not ready"):
        wait_ready(client, timeout_s=0.2, interval_s=0.05)


# --- download_prefix with a stub client (no services) -----------------------------


class StubBody:
    def __init__(self, data: bytes) -> None:
        self.data = data

    def read(self) -> bytes:
        return self.data


class StubClient:
    """Lists the given keys under one bucket; each object's body is its key."""

    def __init__(self, keys: list[str]) -> None:
        self.keys = keys
        self.gets: list[str] = []

    def get_paginator(self, name: str) -> "StubClient":
        assert name == "list_objects_v2"
        return self

    def paginate(self, Bucket: str, Prefix: str) -> list[dict[str, Any]]:
        return [{"Contents": [{"Key": k} for k in self.keys if k.startswith(Prefix)]}]

    def get_object(self, Bucket: str, Key: str) -> dict[str, Any]:
        self.gets.append(Key)
        return {"Body": StubBody(Key.encode())}


def test_download_prefix_keeps_relative_paths(tmp_path: Path) -> None:
    client = StubClient(["bank/", "bank/a/item.yaml", "bank/a/body.tex", "other/x"])
    n = download_prefix(client, "b", "bank", tmp_path)  # type: ignore[arg-type]
    assert n == 2
    assert (tmp_path / "a" / "item.yaml").read_bytes() == b"bank/a/item.yaml"
    assert sorted(p.name for p in tmp_path.rglob("*") if p.is_file()) == ["body.tex", "item.yaml"]


@pytest.mark.parametrize("bad", ["bank/../evil", "bank//x", "bank/a/./x", "bank/a\\x"])
def test_download_prefix_rejects_unsafe_keys_before_writing(tmp_path: Path, bad: str) -> None:
    client = StubClient(["bank/a/ok.tex", bad])
    with pytest.raises(StorageError, match="unsafe key"):
        download_prefix(client, "b", "bank/", tmp_path)  # type: ignore[arg-type]
    assert client.gets == []
    assert list(tmp_path.iterdir()) == []


# --- SeaweedFS (integration) ------------------------------------------------------


@pytest.mark.integration
def test_put_get_exists_round_trip(s3: "S3Client", bucket: str) -> None:
    store: ObjectStore = S3ObjectStore(s3, bucket)
    data = "Ελληνικά $x^2$".encode()
    assert not store.exists("items/x/fig.png")
    store.put("items/x/fig.png", data, "image/png")
    assert store.exists("items/x/fig.png")
    assert store.get("items/x/fig.png") == data
    assert s3.head_object(Bucket=bucket, Key="items/x/fig.png")["ContentType"] == "image/png"
    store.put("plain", b"1")
    assert store.get("plain") == b"1"


@pytest.mark.integration
def test_presigned_url_downloads_the_object(s3: "S3Client", bucket: str) -> None:
    store = S3ObjectStore(s3, bucket)
    store.put("k.pdf", b"%PDF-1.7", "application/pdf")
    url = store.presign_get("k.pdf", expires_s=60)
    with urllib.request.urlopen(url, timeout=10) as resp:
        assert resp.read() == b"%PDF-1.7"


@pytest.mark.integration
def test_wrong_secret_is_refused(bucket: str) -> None:
    good = S3Settings.from_env()
    bad = s3_client(S3Settings(good.endpoint_url, good.access_key, "wrong-secret"))
    with pytest.raises(StorageError, match="refused"):
        wait_ready(bad, timeout_s=5)
    with pytest.raises(ClientError):
        S3ObjectStore(bad, bucket).exists("k")


@pytest.mark.integration
def test_anonymous_request_is_refused(bucket: str) -> None:
    # Control for the credentials: without a signature SeaweedFS answers 403.
    endpoint = S3Settings.from_env().endpoint_url
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(f"{endpoint}/{bucket}", timeout=10)
    assert exc.value.code == 403


@pytest.mark.integration
def test_ensure_buckets_is_idempotent(s3: "S3Client") -> None:
    names = [f"test-{uuid4().hex[:12]}", f"test-{uuid4().hex[:12]}"]
    try:
        assert ensure_buckets(s3, names) == names
        assert ensure_buckets(s3, names) == []
    finally:
        for name in names:
            empty_and_delete_bucket(s3, name)


def test_bucket_names() -> None:
    assert BUCKETS == ("assets", "bank-source", "generations")
