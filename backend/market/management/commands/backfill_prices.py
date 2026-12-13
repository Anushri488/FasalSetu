from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from django.conf import settings as dj_settings

from market.models import MandiPrice
from market.services.datagov import DataGovError, ingest


class Command(BaseCommand):
    help = (
        "Backfill historical prices day-by-day from the data.gov.in 'Variety-wise Daily Market Prices' "
        "resource. Narrow with --state/--commodity: all-India for many days is a lot of data."
    )

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=180)
        parser.add_argument("--skip-recent", type=int, default=0, help="Skip the most recent N days (already loaded)")
        parser.add_argument("--state")
        parser.add_argument("--district")
        parser.add_argument("--commodity")

    def handle(self, *args, **o):
        today = timezone.localdate()
        total = 0
        for i in range(o["days"], o["skip_recent"], -1):
            day = today - timedelta(days=i)
            filters = {
                "State": o["state"], "District": o["district"], "Commodity": o["commodity"],
                "Arrival_Date": day.strftime("%d/%m/%Y"),
            }
            try:
                row = ingest(resource_id=settings.DATA_GOV_IN_HISTORY_RESOURCE_ID, filters=filters, label="datagov-history")
            except DataGovError as exc:
                raise CommandError(f"{day}: {exc}")
            total += row.updated
            # Days older than the raw-retention window only need the compact
            # DailyPrice rows (already built by ingest), so drop the raw rows
            # right away to stay inside free-tier storage.
            keep = dj_settings.PRICE_RETENTION_DAYS
            if keep and day < today - timedelta(days=keep):
                MandiPrice.objects.filter(date=day).delete()
            self.stdout.write(f"{day}: fetched {row.fetched}, saved {row.updated}")
        self.stdout.write(self.style.SUCCESS(f"Backfill complete: {total} records saved."))
