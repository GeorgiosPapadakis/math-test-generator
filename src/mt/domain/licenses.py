"""Licenses allowed for committed items (MT-D6, ADR-0003).

`iep-terms` (MT-D16) is valid in the database but never under `fixtures/`.
"""

FIXTURE_LICENSES: frozenset[str] = frozenset({"own", "CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0"})


def is_fixture_license(license_id: str) -> bool:
    return license_id in FIXTURE_LICENSES
