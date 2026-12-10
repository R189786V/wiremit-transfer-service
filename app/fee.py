from decimal import Decimal, ROUND_HALF_UP

FEE_RATE = Decimal("0.03")  # 3% of the amount
MIN_FEE = Decimal("2.00")   # minimum fee in USD
CENT = Decimal("0.01")      # two decimal places


def calculate_fee(amount) -> Decimal:
    """Return the transfer fee in USD: 3% of amount, minimum 2.00, to 2 decimal places."""
    amount = Decimal(str(amount))
    if amount <= 0:
        raise ValueError("amount must be greater than zero")
    fee = max(amount * FEE_RATE, MIN_FEE)
    return fee.quantize(CENT, rounding=ROUND_HALF_UP)
