"""Restore the archived work/ of a finished session (`restore` in canon_tool.py).

The archiver keeps larger files that repeat in runner/archive-store/ of the instance, once for all sessions.
The session's work.tar.xz holds the other files and lists these in its member shared-files.json.
restore puts both together and checks each shared file against its SHA-256. It also reads archives that hold
every file themselves. It never changes the session folder or replaces an existing file."""

import hashlib
import json
import lzma
import os
import tarfile
from pathlib import Path

from runtime_support import SHARED_LIST, archive_store, replace_file, shared_file


def wanted(name, chosen):
    return not chosen or any(name == path or name.startswith(path + "/") for path in chosen)


def restore_shared(store, kept, target):
    digest = hashlib.sha256()
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".restoring")
    if not shared_file(store, kept["sha256"]).is_file():
        raise FileNotFoundError(f"The stored copy of {target} is missing.")
    try:
        with lzma.open(shared_file(store, kept["sha256"]), "rb") as source, part.open("xb") as out:
            while chunk := source.read(1024 * 1024):
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != kept["sha256"]:
            raise ValueError(f"The stored copy of {target} is damaged.")
        os.utime(part, (kept["mtime"], kept["mtime"]))
        replace_file(part, target)
    except (EOFError, lzma.LZMAError) as exc:
        raise ValueError(f"The stored copy of {target} is damaged.") from exc
    finally:
        part.unlink(missing_ok=True)


def restore(session, destination=None, paths=()):
    """Restore into `destination`, or only list where it is None. Returns the names of the files."""
    session = Path(session).resolve()
    chosen = [path.replace("\\", "/").strip("/") for path in paths]
    store = archive_store(session.parent.parent)
    if destination is not None:
        destination = Path(destination).resolve()
        if destination == session or session in destination.parents:
            raise ValueError("Choose a destination outside the archived session folder.")
    names, shared = [], {}
    with tarfile.open(session / "work.tar.xz", "r|xz") as archive:
        for member in archive:
            if member.name == SHARED_LIST:
                shared = json.load(archive.extractfile(member))["files"]
                continue
            if not wanted(member.name, chosen):
                continue
            if member.isfile():
                names.append(member.name)
                if destination is not None and os.path.lexists(destination / member.name):
                    raise FileExistsError(f"{destination / member.name} already exists. Choose a new folder.")
            if destination is not None:
                archive.extract(member, destination, filter="data")
    for name, kept in shared.items():
        if wanted(name, chosen):
            names.append(name)
            if destination is not None:
                target = (destination / name).resolve()
                if destination not in target.parents:
                    raise ValueError(f"The archive lists a path outside the destination: {name}")
                if target.exists():
                    raise FileExistsError(f"{target} already exists. Choose a new folder.")
                restore_shared(store, kept, target)
    unmatched = [path for path in chosen if not any(wanted(name, [path]) for name in names)]
    if unmatched:
        raise FileNotFoundError("The archive holds no file under " + ", ".join(unmatched) + "."
                                + (" The files under the other paths were restored." if names and destination else ""))
    return sorted(names)
