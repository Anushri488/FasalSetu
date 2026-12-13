"""Guards against data-entry errors in the mandi feed.

Two kinds of bad rows show up in AGMARKNET data:

1. A row whose min/max spread is absurd (modal ₹558, max ₹3,500). Ingest
   clamps min/max to within SPREAD_FACTOR of the modal price.
2. A whole row that is off by roughly 10x (an extra or missing zero), such as
   potato at ₹7,300 when every other mandi reports ~₹650. These are found by
   comparing a mandi's modal price with the crop's national median over the
   recent past; anything more than OUTLIER_FACTOR away is left out of lists,
   averages, recommendations, alerts and forecasts.
"""
from __future__ import annotations

from datetime import timedelta

from django.core.cache import cache

SPREAD_FACTOR = 3  # min/max may be at most 3x away from the modal price
OUTLIER_FACTOR = 4  # modal may be at most 4x away from the crop's national median
BAND_DAYS = 30
MIN_SAMPLES = 30
SAMPLE_LIMIT = 20000


def clamp_range(mn, mx, md):
    """Pull an implausible min/max back towards the modal price."""
    return max(mn, md / SPREAD_FACTOR), min(mx, md * SPREAD_FACTOR)


def price_band(crop_id: int) -> tuple[float, float] | None:
    """(low, high) modal-price limits for a crop, or None if there is too little data."""
    key = f"price-band:{crop_id}"
    band = cache.get(key)
    if band is not None:
        return band or None
    from market.models import DailyPrice
    from market.services.daily import data_date

    since = data_date() - timedelta(days=BAND_DAYS)
    vals = sorted(
        DailyPrice.objects.filter(crop_id=crop_id, date__gte=since).values_list("modal", flat=True)[:SAMPLE_LIMIT]
    )
    if len(vals) < MIN_SAMPLES:
        cache.set(key, (), 6 * 3600)
        return None
    median = vals[len(vals) // 2]
    band = (median / OUTLIER_FACTOR, median * OUTLIER_FACTOR)
    cache.set(key, band, 6 * 3600)
    return band


def in_band(qs, crop_id: int, field: str):
    """Restrict a queryset to modal prices inside the crop's plausible band."""
    band = price_band(crop_id)
    if not band:
        return qs
    return qs.filter(**{f"{field}__gte": band[0], f"{field}__lte": band[1]})


def is_outlier(price, crop_id: int) -> bool:
    band = price_band(crop_id)
    return bool(band) and not (band[0] <= float(price) <= band[1])
