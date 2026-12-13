from django.core.management.base import BaseCommand

from market.models import Crop, State, VehicleType
from market.reference import CROPS, STATES_HI, VEHICLES


class Command(BaseCommand):
    help = "Load crop names (with Hindi), state Hindi names and default vehicle hire rates."

    def handle(self, *args, **opts):
        for name, (hi, cat, featured) in CROPS.items():
            Crop.objects.update_or_create(name=name, defaults={"name_hi": hi, "category": cat, "is_featured": featured})
        for name, hi in STATES_HI.items():
            State.objects.filter(name=name).update(name_hi=hi)
        for name, hi, cap, rate, minc, rf in VEHICLES:
            VehicleType.objects.get_or_create(
                name=name,
                defaults={"name_hi": hi, "capacity_quintals": cap, "rate_per_km": rate, "min_charge": minc, "return_trip_factor": rf},
            )
        self.stdout.write(self.style.SUCCESS(f"Seeded {len(CROPS)} crops, {len(VEHICLES)} vehicle types."))
