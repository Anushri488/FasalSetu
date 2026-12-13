"""One-off fix for rows stored before ingest clamped min/max spreads.

Pulls min/max (raw) and low/high (daily) to within clean.SPREAD_FACTOR of the
modal price. Safe to run again: rows already in range are not touched.
"""
from django.core.management.base import BaseCommand
from django.db.models import F

from market.models import DailyPrice, MandiPrice
from market.services.clean import SPREAD_FACTOR


class Command(BaseCommand):
    help = "Clamp implausible min/max prices to within 3x of the modal price."

    def handle(self, *args, **o):
        k = SPREAD_FACTOR
        n = MandiPrice.objects.filter(max_price__gt=F("modal_price") * k).update(max_price=F("modal_price") * k)
        n += MandiPrice.objects.filter(min_price__lt=F("modal_price") / k).update(min_price=F("modal_price") / k)
        m = DailyPrice.objects.filter(high__gt=F("modal") * k).update(high=F("modal") * k)
        m += DailyPrice.objects.filter(low__lt=F("modal") / k).update(low=F("modal") / k)
        self.stdout.write(self.style.SUCCESS(f"Clamped {n} raw and {m} daily price ranges."))
