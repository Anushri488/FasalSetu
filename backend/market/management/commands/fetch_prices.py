from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from market.models import State
from market.reference import STATES_HI
from market.services.datagov import DataGovError, ingest


class Command(BaseCommand):
    help = "Fetch today's mandi prices from data.gov.in (AGMARKNET) and upsert them."

    def add_arguments(self, parser):
        parser.add_argument("--state", help="e.g. 'Uttar Pradesh' (default: all India)")
        parser.add_argument("--district")
        parser.add_argument("--commodity", help="AGMARKNET name, e.g. Potato")
        parser.add_argument("--limit", type=int, help="Stop after N records (testing)")

    def handle(self, *args, **o):
        filters = {"state": o["state"], "district": o["district"], "commodity": o["commodity"]}
        try:
            row = ingest(
                resource_id=settings.DATA_GOV_IN_RESOURCE_ID, filters=filters, max_records=o["limit"],
                label="datagov-daily", stdout=self.stdout,
            )
        except DataGovError as exc:
            raise CommandError(str(exc))
        for name, hi in STATES_HI.items():
            State.objects.filter(name=name, name_hi="").update(name_hi=hi)
        self.stdout.write(self.style.SUCCESS(
            f"Fetched {row.fetched}, saved {row.updated}, skipped {row.skipped} ({row.params.get('skip_reasons')})"
        ))
