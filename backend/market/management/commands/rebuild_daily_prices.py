from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Max, Min
from django.utils import timezone

from market.models import MandiPrice
from market.services import daily


class Command(BaseCommand):
    help = "Rebuild the compact DailyPrice history from raw prices (all raw data, or the last N days)."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, help="Only the last N days")

    def handle(self, *args, **o):
        if o["days"]:
            end = timezone.localdate()
            start = end - timedelta(days=o["days"])
        else:
            agg = MandiPrice.objects.aggregate(s=Min("date"), e=Max("date"))
            start, end = agg["s"], agg["e"]
        n, d = 0, start
        while d and d <= end:  # month-sized chunks keep each statement small
            chunk_end = min(end, d + timedelta(days=30))
            n += daily.rebuild(d, chunk_end)
            d = chunk_end + timedelta(days=1)
        self.stdout.write(self.style.SUCCESS(f"DailyPrice rows written: {n} ({start} -> {end})"))
