from types import SimpleNamespace

import pytest
import requests

from babylanguage.nlp import media

yt_dlp = pytest.importorskip("yt_dlp")
PROXY = "http://user:pw@proxy.example:8080"


@pytest.fixture
def proxy(monkeypatch):
    monkeypatch.setattr(media, "get_settings", lambda: SimpleNamespace(youtube_proxy=PROXY))


@pytest.mark.parametrize(
    ("error", "message"),
    [
        ("Sign in to confirm you’re not a bot. This helps protect our community.", "bloque"),
        ("Unable to download webpage: HTTP Error 429: Too Many Requests", "bloque"),
        ("Private video", "inaccessible"),
    ],
)
def test_download_errors_are_explained(monkeypatch, tmp_path, error, message):
    def fail(*args, **kwargs):
        raise yt_dlp.utils.DownloadError(error)

    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", fail)
    with pytest.raises(media.MediaError, match=message):
        media.download_youtube_audio("https://www.youtube.com/watch?v=abc", tmp_path)


def test_proxy_is_used_for_audio(monkeypatch, tmp_path, proxy):
    seen = {}

    def extract(self, *args, **kwargs):
        seen["proxy"] = self.params.get("proxy")
        return {"id": "abc", "ext": "m4a"}

    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", extract)
    assert media.download_youtube_audio("url", tmp_path) == tmp_path / "abc.m4a"
    assert seen["proxy"] == PROXY


def test_proxy_is_used_for_subtitles(monkeypatch, proxy):
    seen = {}

    def send(self, request, **kwargs):
        seen.update(kwargs["proxies"])
        raise requests.ConnectionError

    monkeypatch.setattr(requests.Session, "send", send)
    with pytest.raises(requests.ConnectionError):
        media.youtube_subtitles("abcdefghijk", "es")
    assert seen["https"] == PROXY
