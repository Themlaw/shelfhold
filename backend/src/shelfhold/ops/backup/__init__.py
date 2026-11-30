"""Backups: the only writer of the backup directory (contract `backup-dir-sole-writer`).

The rest of the code reaches them through this facade; `store` is imported by `run` alone.
"""

from shelfhold.ops.backup.archive import BackupArchiveError, BackupCostError
from shelfhold.ops.backup.jobs import BACKUP_KIND, VERIFY_KIND, register_backup_job
from shelfhold.ops.backup.restore import (
    DestinationError,
    PassphraseError,
    RestoreIncompleteError,
    RestoreReport,
    restore_archive,
)
from shelfhold.ops.backup.run import (
    ARCHIVE_PATTERN,
    BACKUP_FAILURES,
    BackupError,
    BackupReport,
    BackupService,
    archive_names,
    backup_warnings,
)
from shelfhold.ops.backup.store_missing import StoreOutcome, mark_store_missing, store_is_lost

__all__ = [
    "ARCHIVE_PATTERN",
    "BACKUP_FAILURES",
    "BACKUP_KIND",
    "VERIFY_KIND",
    "BackupArchiveError",
    "BackupCostError",
    "BackupError",
    "BackupReport",
    "BackupService",
    "DestinationError",
    "PassphraseError",
    "RestoreIncompleteError",
    "RestoreReport",
    "StoreOutcome",
    "archive_names",
    "backup_warnings",
    "mark_store_missing",
    "register_backup_job",
    "restore_archive",
    "store_is_lost",
]
