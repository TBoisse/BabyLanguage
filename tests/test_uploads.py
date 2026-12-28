import hashlib
import io

import pytest

from babylanguage.config import get_settings
from babylanguage.services import uploads


@pytest.fixture(autouse=True)
def tmp_upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)


def test_save_and_discard(tmp_path):
    data = b"x" * 5000
    saved = uploads.save_temporary(io.BytesIO(data), "clip.MP4")
    assert saved.path.exists() and saved.path.suffix == ".mp4"
    assert saved.size == 5000
    assert saved.sha256 == hashlib.sha256(data).hexdigest()
    uploads.discard(saved.path)
    assert not saved.path.exists()


def test_too_large_leaves_no_file(tmp_path):
    with pytest.raises(uploads.UploadTooLarge):
        uploads.save_temporary(io.BytesIO(b"x" * (2 * 1024 * 1024)), "big.mp4")
    assert list(tmp_path.iterdir()) == []


def test_images_keep_their_order(tmp_path):
    images = [b"b", b"a", b"c"]
    saved = uploads.save_images(io.BytesIO(data) for data in images)
    assert [p.read_bytes() for p in uploads.saved_images(saved.path)] == images
    assert saved.size == 3
    other = uploads.save_images(io.BytesIO(data) for data in sorted(images))
    assert other.sha256 != saved.sha256  # another order is another text
    uploads.discard(saved.path)
    uploads.discard(other.path)
    assert list(tmp_path.iterdir()) == []


def test_images_share_the_size_limit(tmp_path):
    with pytest.raises(uploads.UploadTooLarge):
        uploads.save_images(io.BytesIO(b"x" * (700 * 1024)) for _ in range(2))
    assert list(tmp_path.iterdir()) == []
