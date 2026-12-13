import re

from django.core.management.base import BaseCommand

from market.models import District, Mandi
from market.services import geo

MAX_FROM_DISTRICT_KM = 80


def clean_market_name(name):
    name = re.sub(r"\(.*?\)", " ", name)
    name = re.sub(r"\b(APMC|Mandi|Market|Yard|F&V|Grain|Veg)\b", " ", name, flags=re.I)
    return " ".join(name.split())


class Command(BaseCommand):
    help = (
        "Find coordinates for mandis using OpenStreetMap Nominatim (1 request/second). "
        "Falls back to the district centre and marks those as approximate."
    )

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=200)
        parser.add_argument("--state")
        parser.add_argument("--retry", action="store_true", help="Retry mandis that failed before")

    def district_centre(self, d: District):
        if d.latitude is None:
            hits = geo.geocode(f"{d.name} district, {d.state.name}", limit=1) or geo.geocode(f"{d.name}, {d.state.name}", limit=1)
            if hits:
                d.latitude, d.longitude = hits[0]["lat"], hits[0]["lon"]
                d.save(update_fields=["latitude", "longitude"])
        return (d.latitude, d.longitude) if d.latitude is not None else None

    def handle(self, *args, **o):
        qs = Mandi.objects.filter(latitude__isnull=True).select_related("district__state")
        if not o["retry"]:
            qs = qs.filter(geocode_attempted=False)
        if o["state"]:
            qs = qs.filter(district__state__name__iexact=o["state"])
        done = approx = failed = 0
        for m in qs[: o["limit"]]:
            d = m.district
            centre = self.district_centre(d)
            name = clean_market_name(m.name) or m.name
            found = None
            for q in (f"{name}, {d.name}, {d.state.name}", f"{name}, {d.state.name}"):
                for hit in geo.geocode(q, limit=3):
                    if centre is None or geo.haversine_km(centre[0], centre[1], hit["lat"], hit["lon"]) <= MAX_FROM_DISTRICT_KM:
                        found = hit
                        break
                if found:
                    break
            m.geocode_attempted = True
            if found:
                m.latitude, m.longitude, m.geo_precision = found["lat"], found["lon"], Mandi.GEO_MARKET
                done += 1
            elif centre:
                m.latitude, m.longitude, m.geo_precision = centre[0], centre[1], Mandi.GEO_DISTRICT
                approx += 1
            else:
                failed += 1
            m.save(update_fields=["latitude", "longitude", "geo_precision", "geocode_attempted"])
            self.stdout.write(f"{m}: {m.geo_precision}")
        self.stdout.write(self.style.SUCCESS(f"Located {done}, approximate {approx}, failed {failed}"))
