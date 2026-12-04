"""
How amounts are written across the platform.

SSP has no cents in daily use, so 25000 SSP is written "25,000".
If an SSP amount ever has a fraction, it is kept ("25,000.50"), so totals stay honest.
Other currencies, like USD, always show their cents: "1,250.00".
"""

from decimal import Decimal


def format_amount(amount, currency=""):
    text = f"{Decimal(str(amount)):,.2f}"
    if currency == "SSP" and text.endswith(".00"):
        return text[:-3]
    return text
