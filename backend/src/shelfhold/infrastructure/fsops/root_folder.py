"""The folder of a library root, made once, before it is a root.

`ConfinedRoot` writes inside a root; this is the one creation that comes first (EF-UX-001: a
fresh install, a library volume mounted empty, a root the path map declares before the first
export). Only the folder itself is made, never a parent: a volume the admin forgot to mount must
be seen, not papered over.
"""

import os
from pathlib import Path


def make_root_folder(path: Path) -> None:
    """Create `path` alone, then fsync the folder that holds it, as `ConfinedRoot.mkdir` does: the
    new entry is on the disk before the sentinel stamped in it next.

    `FileNotFoundError` when nothing is mounted above it, `FileExistsError` when the name is
    taken, `PermissionError` when the volume is not writable.
    """
    os.mkdir(path)
    parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(parent)
    except OSError:  # a file system that cannot sync a folder: the folder is there regardless
        pass
    finally:
        os.close(parent)
