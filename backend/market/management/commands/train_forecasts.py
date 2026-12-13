from datetime import timedelta

from django.db.models import Count
from django.utils import timezone

from django.core.management.base import BaseCommand

from market.models import Crop, Mandi, MandiPrice
from market.services.forecast import run_forecast


class Command(BaseCommand):
    help = "Pre-compute forecasts for the busiest crop+mandi pairs (so API calls are instant)."

    def add_arguments(self, parser):
        parser.add_argument("--top", type=int, default=50)
        parser.add_argument("--crop")

    def handle(self, *args, **o):
        since = timezone.localdate() - timedelta(days=90)
        qs = MandiPrice.objects.filter(date__gte=since)
        if o["crop"]:
            qs = qs.filter(crop__name__iexact=o["crop"])
        pairs = qs.values("crop_id", "mandi_id").annotate(n=Count("date", distinct=True)).order_by("-n")[: o["top"]]
        stats = {}
        for p in pairs:
            run = run_forecast(Crop.objects.get(pk=p["crop_id"]), Mandi.objects.get(pk=p["mandi_id"]))
            stats[run.status] = stats.get(run.status, 0) + 1
            self.stdout.write(f"{run.crop} @ {run.mandi}: {run.status} {run.model_name} MAPE={run.mape}")
        self.stdout.write(self.style.SUCCESS(str(stats)))
