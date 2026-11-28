import pytest

from app.rag.chunking import split_text


def test_short_text_is_one_chunk():
    assert split_text("Μία παράγραφος.", 100, 20) == ["Μία παράγραφος."]


def test_empty_text_has_no_chunks():
    assert split_text("   \n\n ", 100, 20) == []


def test_chunks_respect_the_size_limit():
    text = "\n\n".join(f"Παράγραφος {i}. " + "λέξη " * 30 for i in range(20))
    chunks = split_text(text, 300, 50)
    assert len(chunks) > 1
    assert all(len(c) <= 300 for c in chunks)


def test_neighbouring_chunks_overlap():
    text = "\n\n".join(f"Πρόταση νούμερο {i} με αρκετές λέξεις μέσα." for i in range(30))
    chunks = split_text(text, 200, 60)
    for a, b in zip(chunks, chunks[1:], strict=False):
        tail_words = a.split()[-3:]
        assert " ".join(tail_words) in b


def test_very_long_sentence_is_cut():
    chunks = split_text("α" * 1000, 300, 50)
    assert all(len(c) <= 300 for c in chunks)


def test_overlap_must_be_smaller_than_size():
    with pytest.raises(ValueError):
        split_text("κείμενο", 100, 100)
