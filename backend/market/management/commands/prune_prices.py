from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from market.models import ForecastRun, IngestionLog, MandiPrice


class Command(BaseCommand):
    help = "Delete price rows older than N days (keeps free-tier databases under their size limit)."

    def add_arguments(self, parser):
        parser.add_argument("--keep-days", type=int, default=settings.PRICE_RETENTION_DAYS)

    def handle(self, *args, **o):
        days = o["keep_days"]
        if not days:
            self.stdout.write("PRICE_RETENTION_DAYS is 0: keeping all history.")
            return
        cutoff = timezone.localdate() - timedelta(days=days)
        total = 0
        while True:  # delete in chunks so the transaction stays small
            ids = list(MandiPrice.objects.filter(date__lt=cutoff).values_list("id", flat=True)[:20000])
            if not ids:
                break
            total += MandiPrice.objects.filter(id__in=ids).delete()[0]
        old = timezone.now() - timedelta(days=30)
        ForecastRun.objects.filter(created_at__lt=old).delete()
        IngestionLog.objects.filter(started_at__lt=old).delete()
        self.stdout.write(self.style.SUCCESS(f"Deleted {total} price rows older than {cutoff}."))
