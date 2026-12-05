"""Safe zip extraction shared by the CLI and the GUI (no zip-slip, no symlinks, no zip bombs)."""

from __future__ import annotations

import stat
import zipfile
from pathlib import Path

MAX_UNZIPPED = 50 * 1024 * 1024      # total bytes written when extracting
MAX_ZIP_FILES = 2000


class UploadError(ValueError):
    """The upload or request is not acceptable (reported to the user as HTTP 400)."""


def safe_extract_zip(zf: zipfile.ZipFile, dest: Path) -> None:
    """Extract zf into dest, refusing anything that could escape dest or exhaust the disk."""
    infos = zf.infolist()
    if len(infos) > MAX_ZIP_FILES:
        raise UploadError(f"zip has more than {MAX_ZIP_FILES} entries")
    if sum(i.file_size for i in infos) > MAX_UNZIPPED:
        raise UploadError(f"zip expands to more than {MAX_UNZIPPED // (1024 * 1024)} MB")

    root = dest.resolve()
    written = 0
    for info in infos:
        name = info.filename
        parts = name.replace("\\", "/").split("/")
        if parts[0] == "__MACOSX" or parts[-1] == ".DS_Store":
            continue
        if name.startswith(("/", "\\")) or ".." in parts or (len(name) > 1 and name[1] == ":"):
            raise UploadError(f"unsafe path in zip: {name!r}")
        if stat.S_ISLNK(info.external_attr >> 16):
            raise UploadError(f"symlink in zip is not allowed: {name!r}")
        target = (root / name).resolve()
        if not target.is_relative_to(root):
            raise UploadError(f"unsafe path in zip: {name!r}")
        if info.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(info) as src, open(target, "wb") as out:
            # Count real bytes: a zip header can lie about file_size.
            while chunk := src.read(64 * 1024):
                written += len(chunk)
                if written > MAX_UNZIPPED:
                    raise UploadError("zip expands to too much data")
                out.write(chunk)


def unwrap_single_dir(root: Path) -> Path:
    entries = [p for p in root.iterdir() if p.name != "__MACOSX"]
    return entries[0] if len(entries) == 1 and entries[0].is_dir() else root
