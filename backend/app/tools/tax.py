"""Greek tax calculations as plain functions.

The LLM is bad at arithmetic and may invent numbers, so it never does the maths itself:
it calls these functions as tools and explains the result. They are pure (same input, same output,
no network, no database), which makes them easy to test.

Simplified on purpose: only the income tax scale for wage/pension income, without the tax
reduction for employees, the special rules for young people and children, or the solidarity
history. Rates must be checked against official sources before any real use.
"""

from dataclasses import dataclass

# (upper limit of the bracket in euros, rate). None = no upper limit.
Bracket = tuple[float | None, float]

INCOME_TAX_SCALES: dict[int, list[Bracket]] = {
    2025: [(10_000, 0.09), (20_000, 0.22), (30_000, 0.28), (40_000, 0.36), (None, 0.44)],
    # The 2025 reform lowered the middle brackets and added a 39% bracket, from tax year 2026
    2026: [(10_000, 0.09), (20_000, 0.20), (30_000, 0.26), (40_000, 0.34), (60_000, 0.39), (None, 0.44)],
}

VAT_RATES = {"standard": 0.24, "reduced": 0.13, "super_reduced": 0.06}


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


def calculate_income_tax(income: float, year: int = 2026) -> IncomeTaxResult:
    """Income tax with the progressive scale: every bracket taxes only the part of the income inside it.

    Example for 25,000 in 2026: 10,000 x 9% + 10,000 x 20% + 5,000 x 26% = 900 + 2,000 + 1,300 = 4,200
    """
    if income < 0:
        raise ValueError("income cannot be negative")
    if year not in INCOME_TAX_SCALES:
        raise ValueError(f"no tax scale for {year}; known years: {sorted(INCOME_TAX_SCALES)}")

    lines: list[BracketLine] = []
    total = 0.0
    start = 0.0
    for end, rate in INCOME_TAX_SCALES[year]:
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
    return IncomeTaxResult(income=income, year=year, total_tax=total, effective_rate=effective, brackets=lines)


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
