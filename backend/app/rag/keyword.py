"""Keyword search (BM25) and how its results are combined with vector search.

Embeddings find chunks with the same meaning, but they can miss exact terms: an article number,
"ΚΑΔ 01.11", "άρθρο 21". Keyword search finds those perfectly, and it needs no API at all, so
documents can be searched before their embeddings exist. Using both is called hybrid search.

BM25 scores a chunk higher when it contains the query's words, more so for rare words (a word in
every chunk, like "φόρος", says little) and less for very long chunks.
"""

import math
import re
import unicodedata
from collections import Counter

# Common Greek words that carry no meaning for search (already without accents)
STOPWORDS = set(
    """και του τησ την τον το τα των τη τουσ τισ στο στη στην στον στα στουσ στισ με για απο που ωσ να σε
    ο η οι ειναι κατα μετα εωσ εφοσον οπωσ αυτο αυτη αυτα αυτου αυτησ αν δεν θα ή η οποιο οποια οποιου οποιασ
    οποιεσ οποιοι επι προσ περι υπο δια χωρισ ενα μια μιασ ενοσ ειτε ουτε μονο ποσο ποσοσ πωσ ποια ποιο ποιοσ
    τι ποτε εχει εχουν ισχυει περιπτωση παρ αρθρου""".split()
)
STEM = 6  # Greek words change their ending a lot: φορολογία, φορολογίας -> "φορολο"


# Accented Greek letters -> plain, and final ς -> σ. str.replace runs in C: much faster than str.translate
# with a table or Unicode normalization over millions of characters.
_PLAIN = list(zip("άέήίόύώϊϋΐΰς", "αεηιουωιυιυσ", strict=True))


def tokenize(text: str, normalize: bool = False) -> list[str]:
    """Lowercase, no accents, final ς as σ, no stopwords, each word cut to its first letters.

    normalize=True also joins separate accent marks (for user input; the documents are already composed).
    """
    text = (unicodedata.normalize("NFC", text) if normalize else text).lower()
    for accented, plain in _PLAIN:
        text = text.replace(accented, plain)
    return [w[:STEM] for w in re.findall(r"\w+", text) if w not in STOPWORDS and (len(w) > 1 or w.isdigit())]


class BM25:
    def __init__(self, documents: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.term_counts = [Counter(tokenize(d)) for d in documents]
        self.lengths = [sum(c.values()) for c in self.term_counts]
        self.avg_length = sum(self.lengths) / len(self.lengths) if self.lengths else 0.0
        # Inverted index: word -> the documents that contain it (so we only score those)
        self.postings: dict[str, list[int]] = {}
        for i, counts in enumerate(self.term_counts):
            for term in counts:
                self.postings.setdefault(term, []).append(i)
        n = len(documents)
        self.idf = {t: math.log(1 + (n - len(ids) + 0.5) / (len(ids) + 0.5)) for t, ids in self.postings.items()}

    def search(self, query: str, k: int) -> list[tuple[int, float]]:
        """The k best (document index, score) pairs. Documents without any query word are not returned."""
        scores: dict[int, float] = {}
        for term in set(tokenize(query, normalize=True)):
            for i in self.postings.get(term, []):
                tf = self.term_counts[i][term]
                norm = tf + self.k1 * (1 - self.b + self.b * self.lengths[i] / (self.avg_length or 1))
                scores[i] = scores.get(i, 0.0) + self.idf[term] * tf * (self.k1 + 1) / norm
        return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)[:k]


def reciprocal_rank_fusion(rankings: list[list], key, k: int, c: int = 60) -> list:
    """Merges ranked lists: each item scores 1 / (c + its rank) in every list it appears in.

    Scores from BM25 and from cosine similarity are on different scales and can't be added,
    but ranks can. An item near the top of both lists wins; c = 60 is the usual constant.
    """
    scores: dict = {}
    items: dict = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking):
            item_key = key(item)
            scores[item_key] = scores.get(item_key, 0.0) + 1.0 / (c + rank + 1)
            items.setdefault(item_key, item)
    best = sorted(scores, key=lambda item_key: scores[item_key], reverse=True)[:k]
    return [items[item_key] for item_key in best]
