"""Splitting documents into chunks.

An embedding describes a whole piece of text with one vector, so a 30-page PDF as one vector would be
too vague to search. We cut it into chunks of a few paragraphs. Neighbouring chunks overlap a little,
so a sentence that falls on a border still appears whole in at least one of them.
"""

import re


def split_text(text: str, chunk_size: int = 2000, overlap: int = 250) -> list[str]:
    """Chunks of at most about chunk_size characters, cut at paragraph or sentence borders when possible."""
    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")
    text = re.sub(r"\n{3,}", "\n\n", text.strip())
    if not text:
        return []

    # 1. Pieces that are small enough: paragraphs, and long paragraphs split into sentences
    pieces: list[str] = []
    for para in text.split("\n\n"):
        para = para.strip()
        if len(para) <= chunk_size:
            pieces.append(para)
            continue
        for sentence in re.split(r"(?<=[.;!?])\s+", para):
            # A single very long "sentence" (a table row, a URL list) is cut hard
            while len(sentence) > chunk_size:
                pieces.append(sentence[:chunk_size])
                sentence = sentence[chunk_size - overlap :]
            pieces.append(sentence)

    # 2. Glue pieces together until a chunk is full, then start the next one with the tail of this one
    chunks: list[str] = []
    current = ""
    for piece in pieces:
        candidate = f"{current}\n\n{piece}" if current else piece
        if len(candidate) <= chunk_size:
            current = candidate
            continue
        chunks.append(current)
        tail = current[-overlap:]
        # Start the overlap at a word border, not in the middle of a word
        tail = tail[tail.find(" ") + 1 :] if " " in tail else tail
        current = f"{tail}\n\n{piece}" if len(tail) + len(piece) + 2 <= chunk_size else piece
    if current:
        chunks.append(current)
    return chunks
