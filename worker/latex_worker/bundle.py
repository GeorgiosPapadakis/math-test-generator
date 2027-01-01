"""Check and unpack a job bundle (an uncompressed tar) into an empty job directory.

The bundle is untrusted. Every member is checked before anything is written:
regular files only, relative paths whose segments match `[A-Za-z0-9._-]+` and do
not start with a dot, no duplicates, a file never used as a directory, and
`main.tex` at the root. Limits: request bytes and member count.
"""

import io
import re
import tarfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

MAX_BUNDLE_BYTES = 20 * 1024 * 1024
MAX_MEMBERS = 200
MAX_PATH_CHARS = 200
MAIN_FILE = "main.tex"

_SEGMENT = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]*")

ErrorKind = Literal["bad_request", "limit_exceeded"]


class BundleError(Exception):
    def __init__(self, kind: ErrorKind, detail: str) -> None:
        self.kind: ErrorKind = kind
        self.detail = detail
        super().__init__(f"{kind}: {detail}")


@dataclass(frozen=True)
class _Member:
    info: tarfile.TarInfo
    parts: tuple[str, ...]


def check_path(name: str) -> tuple[str, ...]:
    """Split a member name into safe segments, or raise BundleError(bad_request)."""
    if not name or len(name) > MAX_PATH_CHARS:
        raise BundleError("bad_request", f"bad member name length: {name[:50]!r}")
    # Check the raw string: pathlib would silently drop "." and empty segments.
    parts = tuple(name.split("/"))
    for part in parts:
        if not _SEGMENT.fullmatch(part):
            raise BundleError("bad_request", f"unsafe member name: {name!r}")
    return parts


def _read_members(tar: tarfile.TarFile) -> list[_Member]:
    members: list[_Member] = []
    while (info := tar.next()) is not None:
        if len(members) >= MAX_MEMBERS:
            raise BundleError("limit_exceeded", f"bundle has over {MAX_MEMBERS} files")
        parts = check_path(info.name)
        if not info.isreg():
            raise BundleError("bad_request", f"not a regular file: {info.name!r}")
        members.append(_Member(info, parts))
    return members


def _check_layout(members: list[_Member]) -> None:
    files = {m.parts for m in members}
    if len(files) != len(members):
        raise BundleError("bad_request", "a file appears more than once")
    dirs = {m.parts[:i] for m in members for i in range(1, len(m.parts))}
    clash = files & dirs
    if clash:
        raise BundleError("bad_request", f"used as file and directory: {'/'.join(min(clash))}")
    if (MAIN_FILE,) not in files:
        raise BundleError("bad_request", f"no {MAIN_FILE} at the bundle root")


def extract_bundle(data: bytes, dest: Path) -> list[str]:
    """Check the bundle, then write its files under `dest`. Return the member names.

    Nothing is written unless every member passes the checks.
    """
    if len(data) > MAX_BUNDLE_BYTES:
        raise BundleError("limit_exceeded", f"bundle is over {MAX_BUNDLE_BYTES} bytes")
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
            members = _read_members(tar)
            _check_layout(members)
            for m in members:
                source = tar.extractfile(m.info)
                if source is None:  # pragma: no cover  (isreg() was checked)
                    raise BundleError("bad_request", f"cannot read {m.info.name!r}")
                target = dest.joinpath(*m.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with source, open(target, "xb") as out:
                    out.write(source.read())
    except tarfile.TarError as exc:
        raise BundleError("bad_request", f"not an uncompressed tar archive: {exc}") from exc
    return [m.info.name for m in members]
