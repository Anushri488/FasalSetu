from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import Min
from django.utils import timezone

from market.models import DailyPrice, ForecastRun, IngestionLog, MandiPrice
from market.services import daily


def _chunked_delete(qs):
    total = 0
    while True:  # small batches keep transactions short
        ids = list(qs.values_list("id", flat=True)[:20000])
        if not ids:
            return total
        total += qs.model.objects.filter(id__in=ids).delete()[0]


class Command(BaseCommand):
    help = (
        "Keep the database small: drop raw prices older than PRICE_RETENTION_DAYS "
        "(after saving them into DailyPrice) and DailyPrice older than HISTORY_RETENTION_DAYS."
    )

    def add_arguments(self, parser):
        parser.add_argument("--keep-days", type=int, default=settings.PRICE_RETENTION_DAYS)
        parser.add_argument("--history-days", type=int, default=settings.HISTORY_RETENTION_DAYS)

    def handle(self, *args, **o):
        # Count back from the newest data, not from today: if fetching pauses,
        # the last weeks of prices stay instead of being pruned away.
        today = daily.data_date(fresh=True)
        if o["keep_days"]:
            cutoff = today - timedelta(days=o["keep_days"])
            oldest = MandiPrice.objects.aggregate(d=Min("date"))["d"]
            if oldest and oldest < cutoff:
                daily.rebuild(oldest, cutoff)  # never lose history
            n = _chunked_delete(MandiPrice.objects.filter(date__lt=cutoff))
            self.stdout.write(f"Deleted {n} raw price rows older than {cutoff}.")
        if o["history_days"]:
            hcut = today - timedelta(days=o["history_days"])
            n = _chunked_delete(DailyPrice.objects.filter(date__lt=hcut))
            self.stdout.write(f"Deleted {n} daily history rows older than {hcut}.")
        old = timezone.now() - timedelta(days=30)
        ForecastRun.objects.filter(created_at__lt=old).delete()
        IngestionLog.objects.filter(started_at__lt=old).delete()
