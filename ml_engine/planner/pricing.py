"""Prices are positive integer INR per post. No automatic fallback between modes."""

from enum import StrEnum


class PricingMode(StrEnum):
    COMPETITION_RATE_CARD = "COMPETITION_RATE_CARD"
    MARKETPLACE_CUSTOM = "MARKETPLACE_CUSTOM"


def price_per_post(
    followers: int,
    mode: PricingMode = PricingMode.COMPETITION_RATE_CARD,
    custom_rates: dict | None = None,
    rate_key: str = "post",
) -> int:
    if type(followers) is not int or followers < 0:
        raise ValueError("Follower count must be a nonnegative integer")
    if PricingMode(mode) == PricingMode.MARKETPLACE_CUSTOM:
        price = (custom_rates or {}).get(rate_key)
        if (
            type(price) not in (float, int)
            or price <= 0
            or (type(price) is float and not price.is_integer())
        ):
            raise ValueError("Missing or invalid configured whole-INR rate")
        return int(price)
    for limit, rate in ((10_000, 5000), (50_000, 12000), (250_000, 40000), (1_000_000, 120000)):
        if followers < limit:
            return rate
    return 300000
