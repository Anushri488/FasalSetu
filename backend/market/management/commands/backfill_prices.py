from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from market.services.datagov import DataGovError, ingest


class Command(BaseCommand):
    help = (
        "Backfill historical prices day-by-day from the data.gov.in 'Variety-wise Daily Market Prices' "
        "resource. Narrow with --state/--commodity: all-India for many days is a lot of data."
    )

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=180)
        parser.add_argument("--state")
        parser.add_argument("--district")
        parser.add_argument("--commodity")

    def handle(self, *args, **o):
        today = timezone.localdate()
        total = 0
        for i in range(o["days"], 0, -1):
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
            self.stdout.write(f"{day}: fetched {row.fetched}, saved {row.updated}")
        self.stdout.write(self.style.SUCCESS(f"Backfill complete: {total} records saved."))
