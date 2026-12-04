"""`mt check-licenses` (MT-D6). The iep-terms case is the MT-M1 verification test."""

from pathlib import Path

import pytest

from mt.cli import main


def write_item_yaml(folder: Path, license_line: str) -> Path:
    folder.mkdir(parents=True)
    (folder / "item.yaml").write_text(
        f"id: 00000000-0000-4000-8000-000000000001\n{license_line}\n", encoding="utf-8"
    )
    return folder


def test_iep_terms_fixture_fails_check_licenses(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = write_item_yaml(tmp_path / "fixtures" / "items" / "bank-copy", "license: iep-terms")
    write_item_yaml(tmp_path / "fixtures" / "items" / "ok", "license: own")

    assert main(["check-licenses", str(tmp_path / "fixtures")]) == 1

    err = capsys.readouterr().err
    assert str(bad) in err
    assert "'iep-terms' is not allowed" in err
    assert "1 problem(s) in 2 item(s)" in err


def test_control_allowed_licenses_pass(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # Control for the test above: the same layout with allowed licenses passes.
    for i, lic in enumerate(["own", "CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0"]):
        write_item_yaml(tmp_path / "fixtures" / f"item-{i}", f"license: {lic}")
    assert main(["check-licenses", str(tmp_path / "fixtures")]) == 0
    assert "4 item(s) OK" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("license_line", "message"),
    [
        ("license: MIT", "'MIT' is not allowed"),
        ("license: OWN", "'OWN' is not allowed"),
        ("license: 5", "5 is not allowed"),
        ("source: x", "no 'license' field"),
        ("license: [unclosed", "cannot parse item.yaml"),
    ],
)
def test_bad_license_values_fail(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], license_line: str, message: str
) -> None:
    write_item_yaml(tmp_path / "item", license_line)
    assert main(["check-licenses", str(tmp_path)]) == 1
    assert message in capsys.readouterr().err


def test_yaml_not_a_mapping_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "item.yaml").write_text("- license\n", encoding="utf-8")
    assert main(["check-licenses", str(tmp_path / "item.yaml")]) == 1
    assert "no 'license' field" in capsys.readouterr().err


def test_missing_path_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check-licenses", str(tmp_path / "nope")]) == 1
    assert "path not found" in capsys.readouterr().err


def test_repo_fixtures_pass(repo_root: Path) -> None:
    assert main(["check-licenses", str(repo_root / "fixtures")]) == 0


def test_command_is_required() -> None:
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == 2
