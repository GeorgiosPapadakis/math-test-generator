"""`mt import-bank`: load item folders into the bank (architecture section 6.2, D9).

Source: a local folder of item folders, or `s3://<bucket>/<prefix>` (normally the
private `bank-source` bucket), which is first downloaded to a temporary folder.

Order of work:
1. Load and validate every folder (`mt.bank.folders`). Any problem stops the import.
2. Upload the asset files to the `assets` bucket, **before** the database transaction.
   If the transaction then fails, the uploaded objects stay as orphans. That is
   acceptable: keys are deterministic (`items/<item_id>/<filename>`, MT-D28), so the
   next import overwrites them. Assets of items that exist in the database with a
   status other than `published` are not uploaded, because those items stay untouched.
3. Upsert every item in one transaction with `ItemRepository.upsert_published`.

Running the import twice gives the same rows and no new status events.
"""

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from mt.bank.folders import LoadedItem, load_items
from mt.bank.repository import ItemRepository, UpsertOutcome
from mt.domain import ItemStatus
from mt.storage import ObjectStore, download_prefix

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

CONTENT_TYPES = {".png": "image/png", ".pdf": "application/pdf"}


class BankImportError(Exception):
    """The import source is unusable (bad S3 URI, empty prefix)."""


@dataclass
class ImportSummary:
    outcomes: Counter[UpsertOutcome] = field(default_factory=Counter)
    skipped: Counter[ItemStatus] = field(default_factory=Counter)
    assets_uploaded: int = 0

    def line(self) -> str:
        total = sum(self.outcomes.values())
        skipped = f"{self.outcomes[UpsertOutcome.SKIPPED]} skipped"
        if self.skipped:
            detail = ", ".join(f"{s.value} {n}" for s, n in sorted(self.skipped.items()))
            skipped += f" (status: {detail})"
        return (
            f"import-bank: {total} item(s): "
            f"{self.outcomes[UpsertOutcome.INSERTED]} inserted, "
            f"{self.outcomes[UpsertOutcome.UPDATED]} updated, "
            f"{self.outcomes[UpsertOutcome.UNCHANGED]} unchanged, {skipped}; "
            f"{self.assets_uploaded} asset file(s) uploaded"
        )


def parse_s3_uri(source: str) -> tuple[str, str] | None:
    """`s3://bucket/prefix` -> (bucket, prefix). Anything else -> None (a local path)."""
    if not source.startswith("s3://"):
        return None
    bucket, _, prefix = source.removeprefix("s3://").partition("/")
    if not bucket:
        raise BankImportError(f"{source}: no bucket in the S3 URI")
    return bucket, prefix


def load_source(source: str, client: "S3Client", workdir: Path) -> list[LoadedItem]:
    """Load the item folders of a local path or an S3 prefix (downloaded into `workdir`)."""
    s3 = parse_s3_uri(source)
    if s3 is None:
        return load_items(Path(source))
    bucket, prefix = s3
    if download_prefix(client, bucket, prefix, workdir) == 0:
        raise BankImportError(f"{source}: no objects under this prefix")
    return load_items(workdir)


def import_items(
    loaded: list[LoadedItem], session: Session, assets: ObjectStore, subject: str
) -> ImportSummary:
    summary = ImportSummary()
    repo = ItemRepository(session)

    with session.begin():
        current = repo.statuses([li.item.id for li in loaded])
    for li in loaded:
        if current.get(li.item.id, ItemStatus.PUBLISHED) is not ItemStatus.PUBLISHED:
            continue
        for key, path in li.asset_files.items():
            assets.put(key, path.read_bytes(), CONTENT_TYPES.get(path.suffix))
            summary.assets_uploaded += 1

    with session.begin():
        for li in loaded:
            result = repo.upsert_published(li.item, subject)
            summary.outcomes[result.outcome] += 1
            if result.outcome is UpsertOutcome.SKIPPED:
                summary.skipped[result.status] += 1
    return summary
