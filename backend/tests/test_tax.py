import pytest

from app.tools.tax import calculate_income_tax, calculate_vat


def test_income_in_first_bracket_pays_nine_percent():
    result = calculate_income_tax(8_000, 2026)
    assert result.total_tax == 720.0
    assert len(result.brackets) == 1


def test_example_from_the_documents_2026():
    # 10,000 x 9% + 10,000 x 20% + 5,000 x 26% = 900 + 2,000 + 1,300
    assert calculate_income_tax(25_000, 2026).total_tax == 4_200.0


def test_same_income_paid_more_in_2025():
    # 900 + 2,200 + 1,400
    assert calculate_income_tax(25_000, 2025).total_tax == 4_500.0


def test_top_bracket_only_taxes_the_part_above_its_start():
    result = calculate_income_tax(70_000, 2026)
    # 900 + 2,000 + 2,600 + 3,400 + 7,800 (20,000 x 39%) + 4,400 (10,000 x 44%)
    assert result.total_tax == 21_100.0
    assert result.brackets[-1].taxed_amount == 10_000
    assert result.brackets[-1].rate == 0.44


def test_border_value_stays_in_lower_bracket():
    result = calculate_income_tax(10_000, 2026)
    assert result.total_tax == 900.0
    assert len(result.brackets) == 1


def test_zero_income():
    result = calculate_income_tax(0)
    assert result.total_tax == 0
    assert result.effective_rate == 0


@pytest.mark.parametrize("income,year", [(-1, 2026), (1000, 1999)])
def test_invalid_input_raises(income, year):
    with pytest.raises(ValueError):
        calculate_income_tax(income, year)


def test_vat_on_net_amount():
    r = calculate_vat(100)
    assert (r.net, r.vat, r.gross) == (100, 24, 124)


def test_vat_inside_gross_amount_is_not_24_percent_of_it():
    r = calculate_vat(124, includes_vat=True)
    assert r.vat == 24
    assert r.net == 100


def test_unknown_vat_rate():
    with pytest.raises(ValueError):
        calculate_vat(10, "luxury")
