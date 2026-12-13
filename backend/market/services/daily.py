"""Maintain the compact DailyPrice history table from raw MandiPrice rows."""
from datetime import date

from django.core.cache import cache
from django.db import connection
from django.db.models import Max
from django.utils import timezone

SQL = """
INSERT INTO market_dailyprice (crop_id, mandi_id, date, modal, low, high)
SELECT crop_id, mandi_id, date,
       CAST(ROUND(AVG(modal_price)) AS INTEGER),
       CAST(ROUND(MIN(min_price)) AS INTEGER),
       CAST(ROUND(MAX(max_price)) AS INTEGER)
FROM market_mandiprice
WHERE date >= %s AND date <= %s
GROUP BY crop_id, mandi_id, date
ON CONFLICT (crop_id, mandi_id, date)
DO UPDATE SET modal = excluded.modal, low = excluded.low, high = excluded.high
"""


def data_date(fresh: bool = False) -> date:
    """Newest price date in the database (today if there is none).

    Look-back windows and pruning count back from this date instead of from
    today, so if daily fetching pauses for a while the site keeps showing the
    last data it has (with its real date) rather than going empty.
    """
    today = timezone.localdate()
    d = None if fresh else cache.get("data-date")
    if d is None:
        from market.models import MandiPrice

        d = min(MandiPrice.objects.aggregate(d=Max("date"))["d"] or today, today)
        cache.set("data-date", d, 600)
    return d


def rebuild(start: date, end: date) -> int:
    """(Re)compute DailyPrice rows for every day in [start, end]."""
    if not start or not end:
        return 0
    with connection.cursor() as c:
        c.execute(SQL, [start, end])
        return c.rowcount
