import pytest

from app.tools.tax import calculate_income_tax, calculate_inheritance_tax, calculate_vat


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


# Lower rates of art. 15 par. 1 b-e ΚΦΕ (tax year 2026), on an income of 25,000
@pytest.mark.parametrize(
    "children,age,expected",
    [
        (1, None, 900 + 1_800 + 1_200),  # 9%, 18%, 24%
        (2, None, 900 + 1_600 + 1_100),  # 9%, 16%, 22%
        (3, None, 900 + 900 + 1_000),  # 9%, 9%, 20%
        (4, None, 0 + 0 + 900),  # 0%, 0%, 18%
        (5, None, 0 + 0 + 800),  # 0%, 0%, 16%
        (0, 24, 0 + 0 + 1_300),  # up to 25: 0% up to 20,000
        (0, 28, 900 + 900 + 1_300),  # 26 to 30: 9% up to 20,000
        (1, 28, 900 + 900 + 1_200),  # the lower rate wins
    ],
)
def test_lower_rates_2026(children, age, expected):
    assert calculate_income_tax(25_000, 2026, children, age).total_tax == expected


def test_lower_rates_are_not_applied_before_2026():
    result = calculate_income_tax(25_000, 2025, children=2)
    assert result.total_tax == 4_500.0
    assert result.notes


def test_scale_table_for_2026():
    from app.tools.tax import income_tax_scale

    table = income_tax_scale(2026)
    assert [b["rate"] for b in table["brackets"]] == [0.09, 0.20, 0.26, 0.34, 0.39, 0.44]
    assert table["brackets"][-1] == {"from": 60_000, "to": None, "rate": 0.44}


# Inheritance scales of art. 79 ν. 5219/2025: the "total tax" column of the official tables
@pytest.mark.parametrize(
    "value,category,expected",
    [
        (150_000, "A", 0),
        (300_000, "A", 1_500),
        (600_000, "A", 16_500),
        (700_000, "A", 26_500),  # + 100,000 x 10%
        (100_000, "B", 3_500),
        (300_000, "B", 23_500),
        (72_000, "C", 13_200),
        (267_000, "C", 71_700),
        (50_000, "Γ", 8_800),  # Greek letter works too: 44,000 x 20%
    ],
)
def test_inheritance_scales(value, category, expected):
    assert calculate_inheritance_tax(value, category).total_tax == expected


def test_parental_benefit_is_tax_free_up_to_800000():
    assert calculate_inheritance_tax(500_000, "A", "parental").total_tax == 0
    assert calculate_inheritance_tax(900_000, "A", "parental").total_tax == 10_000


def test_cash_gift_rates():
    assert calculate_inheritance_tax(10_000, "B", "cash_gift").total_tax == 2_000
    assert calculate_inheritance_tax(10_000, "C", "cash_gift").total_tax == 4_000


def test_parental_benefit_only_for_category_a():
    with pytest.raises(ValueError):
        calculate_inheritance_tax(10_000, "B", "parental")


@pytest.mark.parametrize(
    "relationship,category",
    [("child", "A"), ("parent", "A"), ("grandchild", "A"), ("uncle_aunt", "B"), ("sibling", "B"), ("cousin", "C")],
)
def test_category_comes_from_the_relationship(relationship, category):
    from app.tools.tax import category_of

    assert category_of(relationship) == category


@pytest.mark.parametrize(
    "income,children,income_type,expected",
    [
        (25_000, 0, "wages", 4_200 - (777 - 260)),  # 13,000 above 12,000 -> 260 less reduction
        (10_000, 0, "wages", 900 - 777),  # under 12,000: the full reduction
        (8_000, 0, "pension", 0),  # the reduction is limited to the tax (720)
        (60_000, 0, "wages", 16_700),  # 48,000 above 12,000 -> 960 > 777: no reduction left
        (25_000, 0, "business", 4_200),  # freelancers: no reduction
        (25_000, 0, "agriculture", 4_200 - 777),  # professional farmers: no phase-out
    ],
)
def test_tax_reduction_of_article_16(income, children, income_type, expected):
    assert calculate_income_tax(income, 2026, children, income_type=income_type).total_tax == pytest.approx(expected)


def test_five_children_keep_the_whole_reduction():
    r = calculate_income_tax(40_000, 2026, 5, income_type="wages")
    assert r.reduction == min(1_780, r.tax_before_reduction)


def test_without_income_type_only_the_scale():
    r = calculate_income_tax(25_000)
    assert (r.total_tax, r.reduction) == (4_200, 0)
