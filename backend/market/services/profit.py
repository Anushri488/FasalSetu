"""Net-realization calculator.

    Net realization = Quantity x Modal price - (transport + loading + unloading
                      + commission + market fee + other costs)

All money is in ₹, quantities in quintals.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Avg, Max
from django.utils import timezone

from market.models import Crop, Mandi, MandiPrice, VehicleType
from market.services import clean, daily, geo

STALE_AFTER_DAYS = 7
LOOKBACK_DAYS = 20  # matches PRICE_RETENTION_DAYS on the free tier


def money(x) -> float:
    return float(Decimal(str(x)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def latest_modal_price(crop: Crop, mandi: Mandi, variety: str | None = None):
    """Average modal price across varieties on the most recent reported date."""
    since = daily.data_date() - timedelta(days=LOOKBACK_DAYS)
    qs = MandiPrice.objects.filter(crop=crop, mandi=mandi, date__gte=since)
    if variety:
        qs = qs.filter(variety=variety)
    qs = clean.in_band(qs, crop.id, "modal_price")
    last = qs.aggregate(d=Max("date"))["d"]
    if not last:
        return None, None
    avg = qs.filter(date=last).aggregate(p=Avg("modal_price"))["p"]
    return Decimal(avg), last


@dataclass
class CostInputs:
    quantity: Decimal
    loading_per_qtl: Decimal = Decimal("0")
    unloading_per_qtl: Decimal = Decimal("0")
    commission_pct: Decimal = Decimal("0")
    market_fee_pct: Decimal = Decimal("0")
    other_costs: Decimal = Decimal("0")
    vehicle: VehicleType | None = None


def transport_cost(distance_km: float, quantity: Decimal, vehicle: VehicleType | None) -> dict:
    if vehicle is None or distance_km is None:
        return {"cost": 0.0, "trips": 0, "vehicle": None}
    trips = max(1, math.ceil(float(quantity) / float(vehicle.capacity_quintals)))
    per_trip = max(
        float(vehicle.min_charge),
        float(distance_km) * float(vehicle.rate_per_km) * float(vehicle.return_trip_factor),
    )
    return {"cost": money(per_trip * trips), "trips": trips, "vehicle": vehicle.name, "per_trip": money(per_trip)}


def evaluate_option(*, crop, mandi, inputs: CostInputs, origin=None, distance=None, overrides=None) -> dict:
    overrides = overrides or {}
    warnings = []

    if overrides.get("modal_price"):
        price, price_date, price_source = Decimal(str(overrides["modal_price"])), None, "user"
    else:
        price, price_date = latest_modal_price(crop, mandi, overrides.get("variety"))
        price_source = "market"
        if price is None:
            return {
                "mandi_id": mandi.id, "mandi": mandi.name, "district": mandi.district.name,
                "error": f"No price for {crop.name} reported at {mandi.name} in the last {LOOKBACK_DAYS} days.",
            }
        age = (timezone.localdate() - price_date).days
        if age > STALE_AFTER_DAYS:
            warnings.append(f"Latest price is {age} days old.")

    dist_km, dur_min, dist_source = None, None, None
    if overrides.get("distance_km") is not None:
        dist_km, dist_source = float(overrides["distance_km"]), "user"
    elif distance:
        dist_km, dur_min, dist_source = distance["distance_km"], distance.get("duration_min"), distance["source"]
        if mandi.geo_precision == Mandi.GEO_DISTRICT:
            warnings.append("Mandi location is approximate (district centre).")
    elif origin and not mandi.has_location:
        warnings.append("Mandi location unknown; enter distance or transport cost manually.")

    if overrides.get("transport_cost") is not None:
        t = {"cost": money(overrides["transport_cost"]), "trips": None, "vehicle": "user-entered"}
    else:
        t = transport_cost(dist_km, inputs.quantity, inputs.vehicle)

    q = inputs.quantity
    revenue = q * price
    loading = q * inputs.loading_per_qtl
    unloading = q * inputs.unloading_per_qtl
    commission = revenue * inputs.commission_pct / 100
    market_fee = revenue * inputs.market_fee_pct / 100
    other = inputs.other_costs
    total = Decimal(str(t["cost"])) + loading + unloading + commission + market_fee + other
    net = revenue - total

    return {
        "mandi_id": mandi.id,
        "mandi": mandi.name,
        "district": mandi.district.name,
        "state": mandi.district.state.name,
        "modal_price": money(price),
        "price_date": price_date.isoformat() if price_date else None,
        "price_source": price_source,
        "distance_km": dist_km,
        "duration_min": dur_min,
        "distance_source": dist_source,
        "transport": t,
        "costs": {
            "transport": money(t["cost"]),
            "loading": money(loading),
            "unloading": money(unloading),
            "commission": money(commission),
            "market_fee": money(market_fee),
            "other": money(other),
            "total": money(total),
        },
        "revenue": money(revenue),
        "net_realization": money(net),
        "net_per_quintal": money(net / q) if q else 0,
        "warnings": warnings,
    }


def calculate(*, crop, quantity, mandis, origin=None, vehicle=None, overrides_by_mandi=None, **costs) -> dict:
    inputs = CostInputs(quantity=Decimal(str(quantity)), vehicle=vehicle, **{k: Decimal(str(v)) for k, v in costs.items()})
    overrides_by_mandi = overrides_by_mandi or {}

    distances = {}
    if origin:
        located = [m for m in mandis if m.has_location and overrides_by_mandi.get(m.id, {}).get("distance_km") is None]
        for m, d in zip(located, geo.road_distances(origin, [(m.latitude, m.longitude) for m in located])):
            distances[m.id] = d

    options = [
        evaluate_option(
            crop=crop, mandi=m, inputs=inputs, origin=origin, distance=distances.get(m.id),
            overrides=overrides_by_mandi.get(m.id),
        )
        for m in mandis
    ]
    valid = sorted([o for o in options if "error" not in o], key=lambda o: o["net_realization"], reverse=True)
    errors = [o for o in options if "error" in o]

    recommendation = None
    if valid:
        best = valid[0]
        highest_price = max(valid, key=lambda o: o["modal_price"])
        nearest = min(valid, key=lambda o: o["distance_km"] if o["distance_km"] is not None else 1e9)
        recommendation = {
            "mandi_id": best["mandi_id"],
            "mandi": best["mandi"],
            "net_realization": best["net_realization"],
            "gain_vs_next": money(best["net_realization"] - valid[1]["net_realization"]) if len(valid) > 1 else 0,
            "next_mandi": valid[1]["mandi"] if len(valid) > 1 else None,
            "gain_vs_nearest": money(best["net_realization"] - nearest["net_realization"]) if nearest is not best else 0,
            "nearest_mandi": nearest["mandi"],
            "highest_price_mandi": highest_price["mandi"],
            "highest_price_is_best": highest_price is best,
        }

    return {
        "crop": crop.name,
        "quantity_quintals": float(quantity),
        "vehicle": vehicle.name if vehicle else None,
        "options": valid,
        "unavailable": errors,
        "recommendation": recommendation,
        "disclaimer": (
            "Estimate only. Actual sale price depends on quality, arrivals and auction on the day; "
            "vehicle hire and handling charges vary."
        ),
    }
