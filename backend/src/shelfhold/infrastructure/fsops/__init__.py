"""The only writer on the file system (openat2, atomic writes); see importlinter.ini.

Everything under /library goes through `Fsops`; `ConfinedRoot` is the descriptor-relative layer
below it. No other module opens a path for writing there (EF-EXP-060, ENF-SEC-012).
"""

from shelfhold.export.domain.physical_roots import RootState
from shelfhold.infrastructure.fsops.capabilities import Link, RootCapabilities
from shelfhold.infrastructure.fsops.confined import ConfinedRoot, Strategy
from shelfhold.infrastructure.fsops.emitters import EMITTER_PERIMETERS, new_probe_name
from shelfhold.infrastructure.fsops.errors import (
    CopyVerificationError,
    CrossRootError,
    EmitterConditionError,
    EmitterPerimeterError,
    ErasingNameTakenError,
    FileChangedSinceLookError,
    FsopsError,
    LeaseRaceError,
    LinkUnavailableError,
    NotRegularFileError,
    OutsidePathMapError,
    PathEscapeError,
    ReadOnlyFsopsError,
    ReadOnlyRootError,
    ReservedPathError,
    RootBlockedError,
    SentinelFormatError,
    TombstonePendingError,
)
from shelfhold.infrastructure.fsops.facade import (
    BootReport,
    Fsops,
    IndependentCopy,
    RootStatus,
    SamePathState,
)
from shelfhold.infrastructure.fsops.identity import FileIdentity, identity_of
from shelfhold.infrastructure.fsops.openat2 import openat2_supported
from shelfhold.infrastructure.fsops.plain import open_regular
from shelfhold.infrastructure.fsops.reading import GenerationSource, RootReading
from shelfhold.infrastructure.fsops.root_folder import make_root_folder
from shelfhold.infrastructure.fsops.sentinel import create_sentinel, read_sentinel

__all__ = [
    "EMITTER_PERIMETERS",
    "BootReport",
    "ConfinedRoot",
    "CopyVerificationError",
    "CrossRootError",
    "EmitterConditionError",
    "EmitterPerimeterError",
    "ErasingNameTakenError",
    "FileChangedSinceLookError",
    "FileIdentity",
    "Fsops",
    "FsopsError",
    "GenerationSource",
    "IndependentCopy",
    "LeaseRaceError",
    "Link",
    "LinkUnavailableError",
    "NotRegularFileError",
    "OutsidePathMapError",
    "PathEscapeError",
    "ReadOnlyFsopsError",
    "ReadOnlyRootError",
    "ReservedPathError",
    "RootBlockedError",
    "RootCapabilities",
    "RootReading",
    "RootState",
    "RootStatus",
    "SamePathState",
    "SentinelFormatError",
    "Strategy",
    "TombstonePendingError",
    "create_sentinel",
    "identity_of",
    "make_root_folder",
    "new_probe_name",
    "open_regular",
    "openat2_supported",
    "read_sentinel",
]
