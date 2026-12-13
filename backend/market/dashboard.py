from datetime import timedelta

from django.db.models import Avg
from django.utils import timezone

from .models import Crop, Mandi, MandiPrice, Notification, PriceAlert, SavedComparison, VehicleType
from .serializers import (
    CropSerializer, MandiSerializer, NotificationSerializer, PriceAlertSerializer, SavedComparisonSerializer,
)
from .services import clean, profit

DEFAULT_QTY = 20  # quintals, for personalised recommendations


def _state_trend(crop, state):
    """State-wide average modal price: latest week vs previous week."""
    today = timezone.localdate()
    qs = clean.in_band(MandiPrice.objects.filter(crop=crop, mandi__district__state=state), crop.id, "modal_price")
    this = qs.filter(date__gt=today - timedelta(days=7)).aggregate(a=Avg("modal_price"))["a"]
    prev = qs.filter(date__gt=today - timedelta(days=14), date__lte=today - timedelta(days=7)).aggregate(a=Avg("modal_price"))["a"]
    if not this:
        return None
    return {
        "average": round(float(this)),
        "change_pct": round((float(this) - float(prev)) / float(prev) * 100, 1) if prev else None,
    }


def build_dashboard(user):
    from .views import latest_prices, nearby_mandis

    state = user.home_district.state if user.home_district_id else None
    my_crops = list(Crop.objects.filter(usercrop__user=user))
    favs = list(Mandi.objects.filter(favoritemandi__user=user).select_related("district__state"))
    has_loc = user.latitude is not None and user.longitude is not None

    crops_out = []
    for crop in my_crops:
        entry = {"crop": CropSerializer(crop).data, "favorite_prices": [], "best_in_state": None, "state_trend": None}
        if favs:
            entry["favorite_prices"] = latest_prices(crop, mandi_ids=[m.id for m in favs], days=15)
        if state:
            rows = latest_prices(crop, state=state, days=7)
            if rows:
                entry["best_in_state"] = max(rows, key=lambda r: r["modal_price"])
            entry["state_trend"] = _state_trend(crop, state)
        crops_out.append(entry)

    nearby = []
    recommendations = []
    if has_loc:
        try:
            nearby = nearby_mandis(user.latitude, user.longitude, 50, limit=6)
        except Exception:
            nearby = []
        vehicle = VehicleType.objects.filter(name__istartswith="Tractor").first() or VehicleType.objects.first()
        for crop in my_crops[:3]:
            near = nearby_mandis(user.latitude, user.longitude, 100, crop=crop, limit=8, recent_days=7)
            if not near:
                continue
            res = profit.calculate(
                crop=crop, quantity=DEFAULT_QTY,
                mandis=list(Mandi.objects.filter(id__in=[n["id"] for n in near]).select_related("district__state")),
                origin=(user.latitude, user.longitude), vehicle=vehicle,
                loading_per_qtl=5, unloading_per_qtl=5, commission_pct=0, market_fee_pct=0, other_costs=0,
            )
            if res["recommendation"]:
                best = res["options"][0]
                recommendations.append(
                    {
                        "crop": CropSerializer(crop).data,
                        "quantity": DEFAULT_QTY,
                        "vehicle": vehicle.name if vehicle else None,
                        "best": {k: best[k] for k in ("mandi_id", "mandi", "district", "modal_price", "distance_km", "net_per_quintal", "net_realization", "price_date")},
                        **{k: res["recommendation"][k] for k in ("gain_vs_nearest", "nearest_mandi", "highest_price_is_best", "highest_price_mandi")},
                    }
                )

    return {
        "user": {
            "name": user.name, "phone": user.phone, "language": user.language, "village": user.village,
            "state": state.name if state else None,
            "district": user.home_district.name if user.home_district_id else None,
            "has_location": has_loc,
        },
        "crops": crops_out,
        "favorites": MandiSerializer(favs, many=True).data,
        "nearby": nearby,
        "recommendations": recommendations,
        "alerts": PriceAlertSerializer(PriceAlert.objects.filter(user=user, is_active=True).select_related("crop", "mandi")[:10], many=True).data,
        "notifications": NotificationSerializer(Notification.objects.filter(user=user, is_read=False)[:5], many=True).data,
        "unread_count": Notification.objects.filter(user=user, is_read=False).count(),
        "comparisons": SavedComparisonSerializer(SavedComparison.objects.filter(user=user)[:5], many=True).data,
        "last_price_date": MandiPrice.objects.order_by("-date").values_list("date", flat=True).first(),
    }
