import pytest

from babylanguage.languages import LANGUAGES
from babylanguage.models import Profile
from babylanguage.nlp.detection import language_spans, sentences
from babylanguage.nlp.exercises import (
    MAX_SENTENCE_WORDS,
    MIN_SENTENCE_WORDS,
    word_count,
)
from babylanguage.services.samples import offered, samples


@pytest.mark.parametrize("code", LANGUAGES)
def test_three_texts_of_200_words(code):
    texts = samples(code)
    assert [s.key for s in texts] == ["day", "birthday", "trip"]
    for sample in texts:
        assert sample.title and 190 <= sample.words <= 210
        assert not any(c.isdigit() for c in sample.text)
        assert language_spans(sample.text, code)  # raises when it is another language


@pytest.mark.parametrize("code", LANGUAGES)
def test_enough_sentences_for_the_easy_program(code):
    found = set()
    for sample in samples(code):
        for start, end in sentences(sample.text):
            sentence = sample.text[start:end].strip()
            if MIN_SENTENCE_WORDS <= word_count(sentence, code) <= MAX_SENTENCE_WORDS:
                found.add(sentence)
    assert len(found) >= 60  # 40 are needed


def test_texts_done_are_not_offered():
    profile = Profile(source_lang="es", samples_done=["day"])
    assert [s.key for s in offered(profile)] == ["birthday", "trip"]
