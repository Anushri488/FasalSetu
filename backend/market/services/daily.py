"""Maintain the compact DailyPrice history table from raw MandiPrice rows."""
from datetime import date

from django.db import connection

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


def rebuild(start: date, end: date) -> int:
    """(Re)compute DailyPrice rows for every day in [start, end]."""
    if not start or not end:
        return 0
    with connection.cursor() as c:
        c.execute(SQL, [start, end])
        return c.rowcount
