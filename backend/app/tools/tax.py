"""Greek tax calculations as plain functions.

The LLM is bad at arithmetic and may invent numbers, so it never does the maths itself:
it calls these functions as tools and explains the result. They are pure (same input, same output,
no network, no database), which makes them easy to test.

The income tax scale follows article 15 par. 1 of the Income Tax Code (ν. 4172/2013, as codified up to
ν. 5264/2025), the same scale that applies to wages, pensions, business and agricultural profits.
Not included: the tax reduction of article 16, the special rules of par. 2 onwards, and minimum
taxation. Rates must be checked against official sources before any real use.
"""

from dataclasses import dataclass, field

# (upper limit of the bracket in euros, rate). None = no upper limit.
Bracket = tuple[float | None, float]

INCOME_TAX_SCALES: dict[int, list[Bracket]] = {
    2025: [(10_000, 0.09), (20_000, 0.22), (30_000, 0.28), (40_000, 0.36), (None, 0.44)],
    # The 2025 reform lowered the middle brackets and added a 39% bracket, from tax year 2026
    2026: [(10_000, 0.09), (20_000, 0.20), (30_000, 0.26), (40_000, 0.34), (60_000, 0.39), (None, 0.44)],
}

VAT_RATES = {"standard": 0.24, "reduced": 0.13, "super_reduced": 0.06}


def scale_for(year: int, children: int = 0, age: int | None = None) -> tuple[list[Bracket], list[str]]:
    """The scale of a year, with the reduced rates of art. 15 par. 1 b-e (from 2026). Returns (scale, notes)."""
    if year not in INCOME_TAX_SCALES:
        raise ValueError(f"no tax scale for {year}; known years: {sorted(INCOME_TAX_SCALES)}")
    if children < 0:
        raise ValueError("children cannot be negative")
    base = INCOME_TAX_SCALES[year]
    if year < 2026:
        notes = ["reductions for children and young people apply only from tax year 2026"] if children or age else []
        return base, notes
    rates = [rate for _, rate in base]
    notes = []
    if children >= 4:  # par. 1 c: 0% in the first two brackets
        rates[0] = rates[1] = 0.0
    elif children:  # par. 1 b: second bracket 18% / 16% / 9%
        rates[1] = {1: 0.18, 2: 0.16, 3: 0.09}[children]
    if children:  # par. 1 d: third bracket 24% / 22% / 20% / 18%, minus 2 points per child above four
        rates[2] = {1: 0.24, 2: 0.22, 3: 0.20}.get(children, max(0.0, round(0.18 - 0.02 * (children - 4), 2)))
        notes.append(f"reduced rates for {children} dependent child(ren), art. 15 par. 1 b-d")
    if age is not None and age <= 25:  # par. 1 e: 0% up to 20,000 for taxpayers up to 25
        rates[0] = rates[1] = 0.0
        notes.append("0% up to 20,000 for taxpayers up to 25, art. 15 par. 1 e")
    elif age is not None and age <= 30:  # 9% up to 20,000 for 26 to 30 (0% with four or more children)
        rates[0], rates[1] = min(rates[0], 0.09), min(rates[1], 0.09)
        notes.append("9% up to 20,000 for taxpayers 26 to 30, art. 15 par. 1 e")
    return [(end, rate) for (end, _), rate in zip(base, rates, strict=True)], notes


@dataclass
class BracketLine:
    """How much of the income fell in one bracket and the tax on it"""

    start: float
    end: float | None
    rate: float
    taxed_amount: float
    tax: float


@dataclass
class IncomeTaxResult:
    income: float
    year: int
    total_tax: float  # what is paid: scale tax minus the reduction
    effective_rate: float  # total tax / income
    brackets: list[BracketLine]
    notes: list[str] = field(default_factory=list)
    tax_before_reduction: float = 0.0
    reduction: float = 0.0  # art. 16 ΚΦΕ
    income_type: str | None = None


# Art. 16 par. 1 ΚΦΕ: the tax of the scale is reduced by this amount, by number of dependent children
TAX_REDUCTION = {0: 777, 1: 900, 2: 1_120, 3: 1_340, 4: 1_580, 5: 1_780}
INCOME_TYPES = ("wages", "pension", "agriculture", "business")


def tax_reduction(income: float, children: int, income_type: str | None, scale_tax: float) -> tuple[float, list[str]]:
    """The reduction of art. 16 ΚΦΕ, and why.

    - wages and pensions: the full amount up to 12,000 of income, then 20 less per 1,000 above it
      (par. 2), except with 5 or more children.
    - agriculture: only professional farmers (κατ' επάγγελμα, at least 50% of income from farming),
      art. 29 par. 3; par. 2 speaks of wages and pensions only, so no phase-out.
    - business (freelancers, companies of one person): no reduction.
    The reduction can't be larger than the tax itself.
    """
    if income_type is None:
        return 0.0, []
    if income_type not in INCOME_TYPES:
        raise ValueError(f"unknown income_type '{income_type}', use one of {INCOME_TYPES}")
    if income_type == "business":
        return 0.0, ["no tax reduction for business income: art. 16 applies to wages, pensions and farmers"]
    base = TAX_REDUCTION.get(children, TAX_REDUCTION[5] + 220 * (children - 5))
    notes = [f"tax reduction of art. 16 par. 1 ΚΦΕ: {base:,} for {children} dependent child(ren)"]
    if income_type in ("wages", "pension") and income > 12_000 and children < 5:
        cut = (income - 12_000) * 20 / 1_000
        notes.append(f"reduced by 20 per 1,000 above 12,000 (art. 16 par. 2): -{min(cut, base):,.2f}")
        base = max(0.0, base - cut)
    if income_type == "agriculture":
        notes.append("only for professional farmers with at least 50% of income from farming (art. 29 par. 3)")
    reduction = round(min(base, scale_tax), 2)
    if reduction < base:
        notes.append("the reduction is limited to the amount of the tax")
    return reduction, notes


def calculate_income_tax(
    income: float, year: int = 2026, children: int = 0, age: int | None = None, income_type: str | None = None
) -> IncomeTaxResult:
    """Income tax with the progressive scale: every bracket taxes only the part of the income inside it.

    Example for 25,000 in 2026: 10,000 x 9% + 10,000 x 20% + 5,000 x 26% = 900 + 2,000 + 1,300 = 4,200
    With income_type ("wages", "pension", "agriculture", "business") the reduction of art. 16 is taken off:
    a salary of 25,000 pays 4,200 - (777 - 260) = 3,683.
    """
    if income < 0:
        raise ValueError("income cannot be negative")
    scale, notes = scale_for(year, children, age)

    lines: list[BracketLine] = []
    total = 0.0
    start = 0.0
    for end, rate in scale:
        if income <= start:
            break
        top = income if end is None else min(income, end)
        taxed = top - start
        tax = round(taxed * rate, 2)
        lines.append(BracketLine(start=start, end=end, rate=rate, taxed_amount=round(taxed, 2), tax=tax))
        total += tax
        if end is None:
            break
        start = end

    scale_tax = round(total, 2)
    reduction, why = tax_reduction(income, children, income_type, scale_tax)
    total = round(scale_tax - reduction, 2)
    effective = round(total / income, 4) if income else 0.0
    return IncomeTaxResult(income, year, total, effective, lines, notes + why, scale_tax, reduction, income_type)


def income_tax_scale(year: int = 2026, children: int = 0, age: int | None = None) -> dict:
    """The scale as a table, for questions like "which rates apply?" without a specific income"""
    scale, notes = scale_for(year, children, age)
    rows, start = [], 0.0
    for end, rate in scale:
        rows.append({"from": start, "to": end, "rate": rate})
        start = end or start
    return {
        "year": year,
        "brackets": rows,
        "notes": notes,
        "applies_to": "wages, pensions, business and agricultural profits (art. 15 and 29 ΚΦΕ)",
    }


@dataclass
class VatResult:
    net: float
    vat: float
    gross: float
    rate: float


def calculate_vat(amount: float, rate_name: str = "standard", includes_vat: bool = False) -> VatResult:
    """VAT on a net amount, or the VAT inside a gross amount (includes_vat=True)."""
    if amount < 0:
        raise ValueError("amount cannot be negative")
    if rate_name not in VAT_RATES:
        raise ValueError(f"unknown VAT rate '{rate_name}'; use one of {list(VAT_RATES)}")
    rate = VAT_RATES[rate_name]
    if includes_vat:
        net = amount / (1 + rate)
        gross = amount
    else:
        net = amount
        gross = amount * (1 + rate)
    return VatResult(net=round(net, 2), vat=round(gross - net, 2), gross=round(gross, 2), rate=rate)


# Inheritance scales of art. 79 par. 1 of the Property Tax Code (ν. 5219/2025, ΦΕΚ Α' 130/2025, p. 3263),
# per category of art. 78: (width of the bracket, rate). None = the rest.
INHERITANCE_SCALES: dict[str, list[tuple[float | None, float]]] = {
    "A": [(150_000, 0.0), (150_000, 0.01), (300_000, 0.05), (None, 0.10)],
    "B": [(30_000, 0.0), (70_000, 0.05), (200_000, 0.10), (None, 0.20)],
    "C": [(6_000, 0.0), (66_000, 0.20), (195_000, 0.30), (None, 0.40)],
}
CASH_GIFT_RATES = {"A": 0.10, "B": 0.20, "C": 0.40}  # art. 98 par. 2

# Category of art. 78 by relationship of the heir (or receiver) to the deceased (or giver)
RELATIONSHIP_CATEGORY = {
    "spouse": "A",
    "civil_partner": "A",
    "child": "A",
    "grandchild": "A",
    "parent": "A",
    "great_grandchild": "B",
    "grandparent": "B",
    "sibling": "B",
    "nephew_niece": "B",
    "uncle_aunt": "B",
    "step_parent": "B",
    "step_child": "B",
    "child_in_law": "B",
    "parent_in_law": "B",
    "cousin": "C",
    "other_relative": "C",
    "unrelated": "C",
}
PARENTAL_TAX_FREE = 800_000  # art. 98 par. 1: gifts and parental benefits to category A


@dataclass
class TransferTaxResult:
    value: float
    category: str
    kind: str
    total_tax: float
    brackets: list[BracketLine]
    notes: list[str] = field(default_factory=list)


def category_of(relationship: str) -> str:
    if relationship not in RELATIONSHIP_CATEGORY:
        raise ValueError(f"unknown relationship '{relationship}'; use one of {sorted(RELATIONSHIP_CATEGORY)}")
    return RELATIONSHIP_CATEGORY[relationship]


def calculate_inheritance_tax(value: float, category: str = "A", kind: str = "inheritance") -> TransferTaxResult:
    """Tax on an inheritance, gift or parental benefit (ν. 5219/2025, art. 78, 79 and 98).

    kind: "inheritance"; "gift" (scale of art. 79); "parental" (parental benefit or gift to category A:
    10% above 800,000); "cash_gift" (cash gift outside par. 1: 10% / 20% / 40% by category).
    Not included: earlier gifts that are added up, the 10% reduction for disability of 67% or more,
    exemptions (e.g. first home) and foreign tax credits.
    """
    category = category.upper().replace("Α", "A").replace("Β", "B").replace("Γ", "C")
    if category not in INHERITANCE_SCALES:
        raise ValueError("category must be A, B or C (art. 78)")
    if value < 0:
        raise ValueError("value cannot be negative")
    if kind not in ("inheritance", "gift", "parental", "cash_gift"):
        raise ValueError("kind must be inheritance, gift, parental or cash_gift")

    if kind == "parental" or (kind == "cash_gift" and category == "A"):
        if category != "A":
            raise ValueError("the 800,000 tax-free amount is for category A only; use kind='gift'")
        taxed = max(0.0, value - PARENTAL_TAX_FREE)
        tax = round(taxed * 0.10, 2)
        lines = [BracketLine(0, PARENTAL_TAX_FREE, 0.0, min(value, PARENTAL_TAX_FREE), 0.0)]
        if taxed:
            lines.append(BracketLine(PARENTAL_TAX_FREE, None, 0.10, round(taxed, 2), tax))
        return TransferTaxResult(value, category, kind, tax, lines, ["art. 98 par. 1: 10% above 800,000"])
    if kind == "cash_gift":
        rate = CASH_GIFT_RATES[category]
        tax = round(value * rate, 2)
        return TransferTaxResult(
            value,
            category,
            kind,
            tax,
            [BracketLine(0, None, rate, value, tax)],
            ["art. 98 par. 2: cash gift taxed separately, no tax-free amount"],
        )

    lines: list[BracketLine] = []
    total, start = 0.0, 0.0
    for width, rate in INHERITANCE_SCALES[category]:
        end = None if width is None else start + width
        top = value if end is None else min(value, end)
        if top <= start:
            break
        tax = round((top - start) * rate, 2)
        lines.append(BracketLine(start, end, rate, round(top - start, 2), tax))
        total += tax
        if end is None:
            break
        start = end
    return TransferTaxResult(value, category, kind, round(total, 2), lines, ["scale of art. 79 par. 1"])
