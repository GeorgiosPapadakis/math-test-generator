"""Bundle checks of the LaTeX worker (host unit tests; the module is stdlib only)."""

import io
import tarfile
from pathlib import Path

import pytest
from latex_worker.bundle import (
    MAX_BUNDLE_BYTES,
    MAX_MEMBERS,
    BundleError,
    check_path,
    extract_bundle,
)


def tar_of(*members: tarfile.TarInfo | tuple[str, bytes], mode: str = "w:") -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode=mode) as tar:  # type: ignore[call-overload]
        for m in members:
            if isinstance(m, tarfile.TarInfo):
                tar.addfile(m)
            else:
                name, data = m
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


MAIN = ("main.tex", b"\\documentclass{article}")


def special(name: str, kind: bytes, linkname: str = "") -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type = kind
    info.linkname = linkname
    return info


def kind_of(data: bytes, dest: Path) -> str:
    with pytest.raises(BundleError) as exc:
        extract_bundle(data, dest)
    return exc.value.kind


# --- control: a valid bundle ----------------------------------------------------------


def test_valid_bundle_is_extracted(tmp_path: Path) -> None:
    fig = ("items/00000000-0000-4000-8000-000000000001/fig-1.png", b"\x89PNG")
    names = extract_bundle(tar_of(MAIN, fig), tmp_path)
    assert names == ["main.tex", fig[0]]
    assert (tmp_path / "main.tex").read_bytes() == MAIN[1]
    assert (tmp_path / fig[0]).read_bytes() == b"\x89PNG"


# --- unsafe names ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "../evil.tex",
        "items/../../evil",
        "/etc/passwd",
        "./main.tex",
        "items//fig.png",
        "items/",
        ".hidden",
        "items/.hidden.png",
        "a\\b.png",
        "fig png",
        "εικόνα.png",
        "a" * 201,
        "",
    ],
)
def test_unsafe_names_are_rejected(name: str) -> None:
    with pytest.raises(BundleError) as exc:
        check_path(name)
    assert exc.value.kind == "bad_request"


@pytest.mark.parametrize("name", ["main.tex", "items/abc-1/fig_2.png", "a.b.c", "x"])
def test_safe_names_are_accepted(name: str) -> None:
    assert check_path(name) == tuple(name.split("/"))


def test_unsafe_member_writes_nothing(tmp_path: Path) -> None:
    assert kind_of(tar_of(MAIN, ("../evil.tex", b"x")), tmp_path / "job") == "bad_request"
    assert not (tmp_path / "evil.tex").exists()
    assert not (tmp_path / "job").exists()


# --- non-regular members --------------------------------------------------------------


@pytest.mark.parametrize(
    "member",
    [
        special("link.tex", tarfile.SYMTYPE, "/etc/passwd"),
        special("hard.tex", tarfile.LNKTYPE, "main.tex"),
        special("dev", tarfile.CHRTYPE),
        special("fifo", tarfile.FIFOTYPE),
        special("items", tarfile.DIRTYPE),
    ],
)
def test_non_regular_members_are_rejected(tmp_path: Path, member: tarfile.TarInfo) -> None:
    assert kind_of(tar_of(MAIN, member), tmp_path) == "bad_request"
    assert list(tmp_path.iterdir()) == []


# --- layout ---------------------------------------------------------------------------


def test_missing_main_tex(tmp_path: Path) -> None:
    assert kind_of(tar_of(("other.tex", b"x")), tmp_path) == "bad_request"


def test_main_tex_only_in_a_subfolder(tmp_path: Path) -> None:
    assert kind_of(tar_of(("sub/main.tex", b"x")), tmp_path) == "bad_request"


def test_duplicate_member(tmp_path: Path) -> None:
    assert kind_of(tar_of(MAIN, MAIN), tmp_path) == "bad_request"


def test_file_used_as_directory(tmp_path: Path) -> None:
    assert kind_of(tar_of(MAIN, ("items", b"x"), ("items/a.png", b"y")), tmp_path) == "bad_request"


def test_not_a_tar(tmp_path: Path) -> None:
    assert kind_of(b"this is not a tar archive" * 40, tmp_path) == "bad_request"


def test_compressed_tar_is_rejected(tmp_path: Path) -> None:
    assert kind_of(tar_of(MAIN, mode="w:gz"), tmp_path) == "bad_request"


# --- limits ---------------------------------------------------------------------------


def test_too_many_members(tmp_path: Path) -> None:
    files = [(f"f{i}.png", b"") for i in range(MAX_MEMBERS)]
    assert kind_of(tar_of(MAIN, *files), tmp_path) == "limit_exceeded"


def test_control_member_limit_is_inclusive(tmp_path: Path) -> None:
    files = [(f"f{i}.png", b"") for i in range(MAX_MEMBERS - 1)]
    assert len(extract_bundle(tar_of(MAIN, *files), tmp_path)) == MAX_MEMBERS


def test_too_many_bytes(tmp_path: Path) -> None:
    assert kind_of(b"\0" * (MAX_BUNDLE_BYTES + 1), tmp_path) == "limit_exceeded"
