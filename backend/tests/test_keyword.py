from app.rag.keyword import BM25, reciprocal_rank_fusion, tokenize


def test_tokenize_ignores_accents_case_final_sigma_and_stopwords():
    assert tokenize("Ο Φόρος της Αγροτικής") == tokenize("ο φορος αγροτικησ")
    assert "και" not in tokenize("φόρος και ΦΠΑ")


def test_stemming_matches_other_forms_of_a_word():
    assert tokenize("αγροτική")[0] == tokenize("αγροτικής")[0] == tokenize("αγροτικό")[0]


def test_bm25_prefers_the_chunk_with_the_rare_query_word():
    docs = [
        "Ο φόρος εισοδήματος υπολογίζεται με κλίμακα.",
        "Εισόδημα από αγροτική επιχειρηματική δραστηριότητα και ενισχύσεις ΚΑΠ.",
        "Ο φόρος προστιθέμενης αξίας είναι 24%.",
    ]
    best, _ = BM25(docs).search("φορολόγηση αγροτικού εισοδήματος", k=3)[0]
    assert best == 1


def test_bm25_returns_nothing_without_common_words():
    assert BM25(["ΦΠΑ 24%"]).search("καιρός αύριο", k=3) == []


def test_reciprocal_rank_fusion_rewards_items_high_in_both_lists():
    merged = reciprocal_rank_fusion([["a", "b", "c"], ["b", "c", "d"]], key=lambda x: x, k=3)
    assert merged[0] == "b"
    assert set(merged) <= {"a", "b", "c", "d"}
