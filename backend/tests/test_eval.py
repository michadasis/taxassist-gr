"""The evaluation's own helpers: if they misread a number, every score is wrong."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from eval import check, numbers, plain  # noqa: E402


def test_numbers_are_read_in_greek_and_english_format():
    found = numbers("Φόρος 3.683,00 € (or 3,683.00), μείωση 517 € και 24%")
    assert {3683.0, 517.0, 24.0} <= found


def test_plain_ignores_accents_case_and_the_space_before_percent():
    assert plain("Κατηγορία Α' 24 %") == "κατηγορια α' 24%"


def test_a_case_fails_when_the_amount_or_the_tool_is_missing():
    case = {"question": "q", "tools": ["calculate_income_tax"], "amounts": [3683]}
    good = check(case, "Ο φόρος είναι 3.683 €", ["calculate_income_tax"], 0, llm=None)
    bad = check(case, "Ο φόρος είναι 4.200 €", [], 0, llm=None)
    assert all(ok for _, ok, _ in good)
    assert [name for name, ok, _ in bad if not ok] == ["tool calculate_income_tax", "amount 3,683"]
