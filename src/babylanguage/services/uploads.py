"""Uploaded videos and images: no file storage. They are written to temporary files, processed,
then deleted; only their metadata (name, size, SHA-256) is kept so that a source is never
processed twice."""

import hashlib
import shutil
import uuid
from collections.abc import Iterable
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


def _limit() -> int:
    return get_settings().max_upload_mb * 1024 * 1024


def _save(data: BinaryIO, path: Path, limit: int) -> SavedUpload:
    """Copies the stream into `path` while computing its size and hash."""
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


def save_temporary(data: BinaryIO, filename: str) -> SavedUpload:
    suffix = Path(filename).suffix.lower()[:16]
    return _save(data, upload_dir() / f"{uuid.uuid4().hex}{suffix}", _limit())


def save_images(images: Iterable[BinaryIO]) -> SavedUpload:
    """Images of one extraction, in a temporary directory. The hash depends on their order."""
    directory = upload_dir() / uuid.uuid4().hex
    directory.mkdir()
    digest = hashlib.sha256()
    size = 0
    try:
        for i, data in enumerate(images):
            saved = _save(data, directory / f"{i:04}", _limit() - size)
            size += saved.size
            digest.update(bytes.fromhex(saved.sha256))
    except BaseException:
        discard(directory)
        raise
    return SavedUpload(directory, size, digest.hexdigest())


def saved_images(directory: Path) -> list[Path]:
    """In the order they were sent."""
    return sorted(directory.iterdir())


def discard(path: str | Path | None) -> None:
    if not path:
        return
    if (path := Path(path)).is_dir():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)
