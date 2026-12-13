"""Synthetic DEMO data so the app can be tried before a data.gov.in key is set.

Every row is stored with source='demo' and the UI labels it. Remove with
`python manage.py seed_demo --clear` before going live.
"""
import math
import random
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from market.models import Crop, District, Mandi, MandiPrice, State

# Real APMC towns in Uttar Pradesh with approximate coordinates.
MANDIS = [
    ("Kannauj", "Kannauj", 27.0552, 79.9196),
    ("Farrukhabad", "Farrukhabad", 27.3906, 79.5800),
    ("Kanpur(Grain)", "Kanpur", 26.4499, 80.3319),
    ("Etawah", "Etawah", 26.7856, 79.0158),
    ("Mainpuri", "Mainpuri", 27.2350, 79.0270),
    ("Agra", "Agra", 27.1767, 78.0081),
    ("Lucknow", "Lucknow", 26.8467, 80.9462),
    ("Unnao", "Unnao", 26.5393, 80.4878),
    ("Hardoi", "Hardoi", 27.3965, 80.1250),
    ("Aligarh", "Aligarh", 27.8974, 78.0880),
]
# crop: (base ₹/qtl, seasonal amplitude, peak month, volatility)
CROPS = {
    "Potato": (1400, 0.30, 10, 0.020),
    "Wheat": (2450, 0.06, 1, 0.005),
    "Onion": (2200, 0.35, 11, 0.030),
    "Tomato": (1800, 0.45, 7, 0.045),
    "Mustard": (5600, 0.08, 10, 0.008),
}


class Command(BaseCommand):
    help = "Create clearly-labelled DEMO price data (or --clear it)."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=400)
        parser.add_argument("--clear", action="store_true")

    def handle(self, *args, **o):
        if o["clear"]:
            demo_mandis = list(MandiPrice.objects.filter(source="demo").values_list("mandi_id", flat=True).distinct())
            n, _ = MandiPrice.objects.filter(source="demo").delete()
            from market.models import DailyPrice
            DailyPrice.objects.filter(mandi_id__in=demo_mandis).exclude(mandi__in=MandiPrice.objects.values("mandi")).delete()
            self.stdout.write(self.style.WARNING(f"Deleted {n} demo rows."))
            return
        rnd = random.Random(7)
        up, _ = State.objects.get_or_create(name="Uttar Pradesh", defaults={"name_hi": "उत्तर प्रदेश"})
        mandis = []
        for name, dist, lat, lon in MANDIS:
            d, _ = District.objects.get_or_create(state=up, name=dist)
            m, _ = Mandi.objects.get_or_create(district=d, name=name)
            if m.latitude is None:
                m.latitude, m.longitude, m.geo_precision, m.geocode_attempted = lat, lon, Mandi.GEO_MARKET, True
                m.save()
            mandis.append(m)
        today = timezone.localdate()
        rows = []
        for cname, (base, amp, peak, vol) in CROPS.items():
            crop, _ = Crop.objects.get_or_create(name=cname)
            for mi, m in enumerate(mandis):
                offset = 1 + rnd.uniform(-0.08, 0.08)
                walk = 0.0
                for i in range(o["days"], -1, -1):
                    day = today - timedelta(days=i)
                    walk = walk * 0.97 + rnd.gauss(0, vol)
                    if day.weekday() == 6 or rnd.random() < 0.08:  # closed Sundays / missing reports
                        continue
                    season = amp * math.cos(2 * math.pi * (day.month - peak) / 12)
                    trend = 0.04 * (o["days"] - i) / 365
                    modal = base * offset * (1 + season + walk + trend)
                    spread = modal * rnd.uniform(0.06, 0.15)
                    rows.append(MandiPrice(
                        mandi=m, crop=crop, variety="Local" if cname != "Wheat" else "Dara", grade="FAQ", date=day,
                        min_price=Decimal(round(modal - spread)), max_price=Decimal(round(modal + spread)),
                        modal_price=Decimal(round(modal)), arrival_qty=Decimal(round(rnd.uniform(20, 400), 1)),
                        source="demo",
                    ))
        MandiPrice.objects.bulk_create(rows, batch_size=2000, ignore_conflicts=True)
        from market.services import daily
        daily.rebuild(today - timedelta(days=o["days"]), today)
        self.stdout.write(self.style.SUCCESS(f"Created up to {len(rows)} DEMO price rows for {len(mandis)} UP mandis."))
