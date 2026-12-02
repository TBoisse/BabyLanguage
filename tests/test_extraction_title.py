from datetime import UTC, datetime

from babylanguage.api.extraction import clean_title
from babylanguage.api.schemas import ExtractionOut
from babylanguage.models import Extraction, ExtractionStatus, SourceType, text_excerpt


def _extraction(**fields):
    defaults = {
        "id": 1,
        "source_type": SourceType.TEXT,
        "status": ExtractionStatus.DONE,
        "error": None,
        "word_count": 0,
        "created_at": datetime.now(UTC),
    }
    return Extraction(**(defaults | fields))


def test_text_excerpt_first_ten_words():
    text = "qué nos\naporta Dostoievski, quién fue él y por\nqué es importante su vida"
    assert text_excerpt(text) == "qué nos aporta Dostoievski, quién fue él y por qué…"
    assert text_excerpt("Hola a todos.") == "Hola a todos."


def test_text_excerpt_without_spaces_is_capped():
    text = "ドストエフスキーはモスクワで生まれた。" * 10
    excerpt = text_excerpt(text)
    assert excerpt.endswith("…") and len(excerpt) == 81


def test_display_title_fallbacks():
    assert (
        _extraction(title="Dostoïevski", source_text="Hola a todos.").display_title == "Dostoïevski"
    )
    assert _extraction(source_text="Hola a todos.").display_title == "Hola a todos."
    # Video not transcribed yet: file name, then the URL.
    video = _extraction(source_type=SourceType.VIDEO, file_name="clip.mp4")
    assert video.display_title == "clip.mp4"
    url = "https://www.youtube.com/watch?v=abc"
    assert _extraction(source_type=SourceType.YOUTUBE, source_url=url).display_title == url


def test_extraction_out_exposes_both_titles():
    out = ExtractionOut.model_validate(_extraction(source_text="Hola a todos.")).model_dump()
    assert out["title"] == "Hola a todos." and out["custom_title"] is None
    out = ExtractionOut.model_validate(_extraction(title="Mi título", source_text="Hola."))
    assert (out.title, out.custom_title) == ("Mi título", "Mi título")


def test_extraction_detail_dict_validates_again():
    # FastAPI validates the dict returned by `extraction_detail` against the response model.
    from babylanguage.api.schemas import ExtractionDetailOut

    dumped = ExtractionOut.model_validate(_extraction(title="Mi título", source_text="Hola."))
    detail = ExtractionDetailOut.model_validate({**dumped.model_dump(), "words": []})
    assert (detail.title, detail.custom_title) == ("Mi título", "Mi título")
    dumped = ExtractionOut.model_validate(_extraction(source_text="Hola a todos."))
    detail = ExtractionDetailOut.model_validate({**dumped.model_dump(), "words": []})
    assert (detail.title, detail.custom_title) == ("Hola a todos.", None)


def test_clean_title():
    assert clean_title("  Mon   titre \n") == "Mon titre"
    assert clean_title("   ") is None
    assert clean_title(None) is None
