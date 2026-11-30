"""Uploaded videos: no file storage. The video is written to a temporary file, transcribed,
then deleted; only its metadata (name, size, SHA-256) is kept so it never has to be
uploaded again."""

import hashlib
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from babylanguage.config import get_settings

_CHUNK = 1024 * 1024


class UploadTooLarge(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class SavedUpload:
    path: Path
    size: int
    sha256: str


def upload_dir() -> Path:
    path = Path(get_settings().upload_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_temporary(data: BinaryIO, filename: str) -> SavedUpload:
    """Copies the stream into a temporary file while computing its size and hash."""
    limit = get_settings().max_upload_mb * 1024 * 1024
    suffix = Path(filename).suffix.lower()[:16]
    path = upload_dir() / f"{uuid.uuid4().hex}{suffix}"
    digest = hashlib.sha256()
    size = 0
    try:
        with path.open("wb") as out:
            while chunk := data.read(_CHUNK):
                size += len(chunk)
                if size > limit:
                    raise UploadTooLarge
                digest.update(chunk)
                out.write(chunk)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return SavedUpload(path, size, digest.hexdigest())


def discard(path: str | Path | None) -> None:
    if path:
        Path(path).unlink(missing_ok=True)
