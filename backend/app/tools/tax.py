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
    total_tax: float
    effective_rate: float  # total tax / income
    brackets: list[BracketLine]
    notes: list[str] = field(default_factory=list)


def calculate_income_tax(income: float, year: int = 2026, children: int = 0, age: int | None = None) -> IncomeTaxResult:
    """Income tax with the progressive scale: every bracket taxes only the part of the income inside it.

    Example for 25,000 in 2026: 10,000 x 9% + 10,000 x 20% + 5,000 x 26% = 900 + 2,000 + 1,300 = 4,200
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

    total = round(total, 2)
    effective = round(total / income, 4) if income else 0.0
    return IncomeTaxResult(income, year, total, effective, lines, notes)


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
