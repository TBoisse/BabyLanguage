"""Getting text out of videos: YouTube subtitles, otherwise local speech-to-text
(faster-whisper, `stt` extra). Synchronous, long-running functions."""

import io
import re
import tempfile
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import CouldNotRetrieveTranscript

from babylanguage.config import get_settings
from babylanguage.languages import get_language

_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


class MediaError(RuntimeError):
    pass


def youtube_video_id(url: str) -> str:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").removeprefix("www.").removeprefix("m.")
    candidate = None
    if host == "youtu.be":
        candidate = parsed.path.lstrip("/").split("/")[0]
    elif host in {"youtube.com", "music.youtube.com"}:
        if parsed.path == "/watch":
            candidate = parse_qs(parsed.query).get("v", [None])[0]
        else:
            parts = parsed.path.strip("/").split("/")
            if len(parts) >= 2 and parts[0] in {"shorts", "embed", "live", "v"}:
                candidate = parts[1]
    if not candidate or not _VIDEO_ID.match(candidate):
        raise MediaError("Lien YouTube invalide")
    return candidate


def youtube_subtitles(video_id: str, source: str) -> str | None:
    """Subtitles in the source language (manual ones preferred), or None."""
    lang = get_language(source)
    accepted = {source, *lang.youtube_codes}
    try:
        transcripts = list(YouTubeTranscriptApi().list(video_id))
    except CouldNotRetrieveTranscript:
        return None
    matching = [t for t in transcripts if t.language_code.split("-")[0] in accepted]
    if not matching:
        return None
    matching.sort(key=lambda t: t.is_generated)
    fetched = matching[0].fetch()
    return "\n".join(snippet.text for snippet in fetched)


def download_youtube_audio(url: str, directory: Path) -> Path:
    try:
        import yt_dlp
    except ImportError as exc:
        raise MediaError("Speech-to-text indisponible (installer l'extra `stt`)") from exc
    options = {
        "format": "bestaudio/best",
        "outtmpl": str(directory / "%(id)s.%(ext)s"),
        "quiet": True,
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=True)
        return Path(ydl.prepare_filename(info))


@lru_cache(maxsize=1)
def _whisper():
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise MediaError("Speech-to-text indisponible (installer l'extra `stt`)") from exc
    return WhisperModel(get_settings().whisper_model, device="auto", compute_type="int8")


def transcribe(path: Path) -> str:
    """The language is not forced on Whisper: the language check happens afterwards."""
    segments, _info = _whisper().transcribe(str(path), vad_filter=True)
    return "\n".join(segment.text.strip() for segment in segments)


# Whisper code when it is not ours.
_WHISPER_LANGUAGES = {"nb": "no"}


def transcribe_speech(data: bytes, code: str) -> str:
    """Sentence read aloud by the user, in a known language."""
    model = _whisper()
    from av.error import FFmpegError  # `stt` extra, checked by `_whisper`

    try:
        segments, _info = model.transcribe(
            io.BytesIO(data), language=_WHISPER_LANGUAGES.get(code, code), vad_filter=True
        )
        return " ".join(segment.text.strip() for segment in segments)
    except (FFmpegError, IndexError) as exc:  # not audio, or no audio track
        raise MediaError("Enregistrement illisible") from exc


def youtube_text(url: str, source: str) -> str:
    video_id = youtube_video_id(url)
    subtitles = youtube_subtitles(video_id, source)
    if subtitles:
        return subtitles
    with tempfile.TemporaryDirectory() as tmp:
        return transcribe(download_youtube_audio(url, Path(tmp)))
