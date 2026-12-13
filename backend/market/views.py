from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from django.db.models import Avg, Count, Max, Min, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes, throttle_classes
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from .models import (
    Crop, DailyPrice, District, FavoriteMandi, IngestionLog, Mandi, MandiPrice, Notification, PriceAlert,
    SavedComparison, State, UserCrop, VehicleType,
)
from .serializers import (
    CropSerializer, DistrictSerializer, FavoriteMandiSerializer, MandiSerializer, NotificationSerializer,
    PriceAlertSerializer, ProfitRequestSerializer, SavedComparisonSerializer, StateSerializer,
    VehicleTypeSerializer,
)
from .services import forecast as forecast_svc
from .services import clean, daily, geo, profit


class ExternalThrottle(UserRateThrottle):
    """Stricter limit for endpoints that call OSRM/Nominatim or train models
    (per user when logged in, per IP otherwise)."""

    scope = "external"


# ------------------------------------------------------------------ helpers
def _resolve(model, value, field="name"):
    if value in (None, ""):
        return None
    value = str(value).strip()
    if value.isdigit():
        obj = model.objects.filter(pk=int(value)).first()
    else:
        obj = model.objects.filter(**{f"{field}__iexact": value}).first()
    if obj is None:
        raise ValidationError({model.__name__.lower(): f"Unknown {model.__name__.lower()} '{value}'."})
    return obj


def _int(request, name, default, lo, hi):
    try:
        v = int(request.query_params.get(name, default))
    except (TypeError, ValueError):
        raise ValidationError({name: "Must be a number."})
    return max(lo, min(hi, v))


def _float(request, name):
    try:
        return float(request.query_params[name])
    except (KeyError, TypeError, ValueError):
        raise ValidationError({name: "Required number."})


def _price_row(p: MandiPrice, today):
    m = p.mandi
    return {
        "mandi_id": m.id,
        "market": m.name,
        "district": m.district.name,
        "state": m.district.state.name,
        "variety": p.variety,
        "grade": p.grade,
        "min_price": float(p.min_price),
        "max_price": float(p.max_price),
        "modal_price": float(p.modal_price),
        "date": p.date.isoformat(),
        "days_old": (today - p.date).days,
        "lat": m.latitude,
        "lon": m.longitude,
        "source": p.source,
    }


def latest_prices(crop, *, state=None, district=None, mandi_ids=None, days=15):
    """Most recent record per (mandi, variety) within the lookback window."""
    today = timezone.localdate()
    qs = MandiPrice.objects.filter(crop=crop, date__gte=daily.data_date() - timedelta(days=days)).select_related(
        "mandi__district__state"
    )
    if state:
        qs = qs.filter(mandi__district__state=state)
    if district:
        qs = qs.filter(mandi__district=district)
    if mandi_ids is not None:
        qs = qs.filter(mandi_id__in=mandi_ids)
    qs = clean.in_band(qs, crop.id, "modal_price")
    seen, rows = set(), []
    for p in qs.order_by("-date", "mandi_id"):
        key = (p.mandi_id, p.variety, p.grade)
        if key in seen:
            continue
        seen.add(key)
        rows.append(_price_row(p, today))
    return rows


# ------------------------------------------------------------------ reference data
@api_view(["GET"])
def crops(request):
    qs = Crop.objects.all()
    if request.query_params.get("with_prices") == "1":
        qs = qs.annotate(n=Count("prices")).filter(n__gt=0)
    if q := request.query_params.get("search"):
        qs = qs.filter(Q(name__icontains=q) | Q(name_hi__icontains=q))
    if cat := request.query_params.get("category"):
        qs = qs.filter(category=cat)
    return Response(CropSerializer(qs, many=True).data)


@api_view(["GET"])
def states(request):
    return Response(StateSerializer(State.objects.all(), many=True).data)


@api_view(["GET"])
def districts(request):
    qs = District.objects.all()
    if s := request.query_params.get("state"):
        qs = qs.filter(state=_resolve(State, s))
    # With a crop, list only districts that have reported it recently, so the
    # farmer never picks a district that will show an empty table.
    if c := request.query_params.get("crop"):
        since = daily.data_date() - timedelta(days=15)
        qs = qs.filter(mandis__prices__crop=_resolve(Crop, c), mandis__prices__date__gte=since).distinct()
    return Response(DistrictSerializer(qs, many=True).data)


@api_view(["GET"])
def mandis(request):
    qs = Mandi.objects.select_related("district__state")
    if s := request.query_params.get("state"):
        qs = qs.filter(district__state=_resolve(State, s))
    if d := request.query_params.get("district"):
        qs = qs.filter(district=_resolve(District, d))
    if q := request.query_params.get("search"):
        qs = qs.filter(Q(name__icontains=q) | Q(district__name__icontains=q))
    if c := request.query_params.get("crop"):
        qs = qs.filter(prices__crop=_resolve(Crop, c)).distinct()
    return Response(MandiSerializer(qs[:1000], many=True).data)


@api_view(["GET"])
def mandi_detail(request, pk):
    m = get_object_or_404(Mandi.objects.select_related("district__state"), pk=pk)
    since = daily.data_date() - timedelta(days=15)
    recent = (
        MandiPrice.objects.filter(mandi=m, date__gte=since).select_related("crop", "mandi__district__state")
        .order_by("-date")
    )
    seen, rows, today = set(), [], timezone.localdate()
    for p in recent:
        if (p.crop_id, p.variety) in seen:
            continue
        seen.add((p.crop_id, p.variety))
        rows.append({**_price_row(p, today), "crop_id": p.crop_id, "crop": p.crop.name, "crop_hi": p.crop.name_hi})
    return Response({"mandi": MandiSerializer(m).data, "prices": rows})


@api_view(["GET"])
def vehicles(request):
    return Response(VehicleTypeSerializer(VehicleType.objects.all(), many=True).data)


@api_view(["GET"])
def meta(request):
    agg = MandiPrice.objects.aggregate(last=Max("date"), n=Count("id"))
    agg["first"] = DailyPrice.objects.aggregate(d=Min("date"))["d"]
    last_run = IngestionLog.objects.filter(status="ok").first()
    return Response(
        {
            "last_price_date": agg["last"],
            "first_price_date": agg["first"],
            "total_records": agg["n"],
            "history_days": DailyPrice.objects.values("date").distinct().count(),
            "mandis": Mandi.objects.count(),
            "crops": Crop.objects.count(),
            "last_fetch_at": last_run.finished_at if last_run else None,
            "sources": [
                {"name": "data.gov.in (AGMARKNET, DMI, Ministry of Agriculture & Farmers Welfare)", "url": "https://data.gov.in"},
                {"name": "OpenStreetMap / Nominatim", "url": "https://www.openstreetmap.org/copyright"},
                {"name": "OSRM routing", "url": "https://project-osrm.org"},
            ],
            "note": "Prices are market-reported daily wholesale prices in ₹/quintal, not guaranteed transaction prices.",
        }
    )


# ------------------------------------------------------------------ Module 1: price explorer
@api_view(["GET"])
def prices(request):
    crop = _resolve(Crop, request.query_params.get("crop"))
    if not crop:
        raise ValidationError({"crop": "Required."})
    state = _resolve(State, request.query_params.get("state"))
    district = _resolve(District, request.query_params.get("district"))
    days = _int(request, "days", 15, 1, 20)
    rows = latest_prices(crop, state=state, district=district, days=days)

    if q := (request.query_params.get("search") or "").strip().lower():
        rows = [r for r in rows if q in r["market"].lower() or q in r["district"].lower() or q in r["variety"].lower()]
    sort = request.query_params.get("sort", "modal_desc")
    keyfn = {
        "modal_desc": (lambda r: -r["modal_price"]),
        "modal_asc": (lambda r: r["modal_price"]),
        "date": (lambda r: r["days_old"]),
        "name": (lambda r: r["market"].lower()),
    }.get(sort, lambda r: -r["modal_price"])
    rows.sort(key=keyfn)

    modal = [r["modal_price"] for r in rows]
    return Response(
        {
            "crop": CropSerializer(crop).data,
            "state": state.name if state else None,
            "district": district.name if district else None,
            "last_updated": max((r["date"] for r in rows), default=None),
            "count": len(rows),
            "summary": {
                "highest": max(modal, default=None),
                "lowest": min(modal, default=None),
                "average": round(sum(modal) / len(modal)) if modal else None,
            },
            "unit": "₹/quintal",
            "prices": rows[:500],
        }
    )


# ------------------------------------------------------------------ Module 4: history
def _series_stats(series):
    if not series:
        return None
    vals = [s["modal"] for s in series]
    hi = max(series, key=lambda s: s["max"])
    lo = min(series, key=lambda s: s["min"])
    first, last = series[0]["modal"], series[-1]["modal"]
    return {
        "first": first,
        "last": last,
        "average": round(sum(vals) / len(vals)),
        "highest": hi["max"],
        "highest_date": hi["date"],
        "lowest": lo["min"],
        "lowest_date": lo["date"],
        "change_pct": round((last - first) / first * 100, 1) if first else None,
        "direction": "up" if last > first * 1.02 else "down" if last < first * 0.98 else "stable",
    }


def _window_changes(series):
    """% change of latest price vs. average of the window, for 7/30/90/180 days."""
    if not series:
        return {}
    last_date = timezone.datetime.fromisoformat(series[-1]["date"]).date()
    last = series[-1]["modal"]
    out = {}
    for w in (7, 30, 90, 180):
        start = (last_date - timedelta(days=w)).isoformat()
        win = [s["modal"] for s in series if s["date"] >= start]
        if len(win) >= 2:
            avg = sum(win) / len(win)
            out[str(w)] = {"average": round(avg), "change_pct": round((last - win[0]) / win[0] * 100, 1)}
    return out


@api_view(["GET"])
def price_history(request):
    crop = _resolve(Crop, request.query_params.get("crop"))
    if not crop:
        raise ValidationError({"crop": "Required."})
    days = _int(request, "days", 30, 7, 730)
    anchor = daily.data_date()
    since = anchor - timedelta(days=days)
    stats_since = anchor - timedelta(days=max(days, 180))
    variety = request.query_params.get("variety")

    mandi_param = request.query_params.get("mandi") or request.query_params.get("mandis") or ""
    mandi_ids = [int(x) for x in mandi_param.split(",") if x.strip().isdigit()][:6]
    state = _resolve(State, request.query_params.get("state"))
    if not mandi_ids and not state:
        raise ValidationError({"mandi": "Give one or more mandi ids, or a state for a state-wide average."})

    # Long-term history lives in the compact DailyPrice table; a specific
    # variety is only available from recent raw rows.
    if variety:
        base = MandiPrice.objects.filter(crop=crop, date__gte=stats_since, variety=variety)
        modal_f, low_f, high_f = "modal_price", "min_price", "max_price"
    else:
        base = DailyPrice.objects.filter(crop=crop, date__gte=stats_since)
        modal_f, low_f, high_f = "modal", "low", "high"
    base = clean.in_band(base, crop.id, modal_f)

    groups = []
    if mandi_ids:
        for m in Mandi.objects.filter(id__in=mandi_ids).select_related("district__state"):
            groups.append(({"id": m.id, "name": m.name, "district": m.district.name}, base.filter(mandi=m)))
    else:
        groups.append(({"id": None, "name": f"{state.name} (average)", "district": None}, base.filter(mandi__district__state=state)))

    out = []
    for label, qs in groups:
        rows = qs.values("date").annotate(modal=Avg(modal_f), min=Min(low_f), max=Max(high_f), n=Count("id")).order_by("date")
        full = [
            {"date": r["date"].isoformat(), "modal": round(float(r["modal"])), "min": float(r["min"]), "max": float(r["max"]), "markets": r["n"]}
            for r in rows
        ]
        window = [s for s in full if s["date"] >= since.isoformat()]
        out.append({**label, "series": window, "stats": _series_stats(window), "periods": _window_changes(full)})

    varieties = list(
        MandiPrice.objects.filter(crop=crop, mandi_id__in=mandi_ids or [], date__gte=since)
        .exclude(variety="").values_list("variety", flat=True).distinct()[:30]
    )
    return Response({"crop": CropSerializer(crop).data, "days": days, "unit": "₹/quintal", "varieties": varieties, "mandis": out})


# ------------------------------------------------------------------ Module 2: nearby
@api_view(["GET"])
@throttle_classes([ExternalThrottle])
def geocode(request):
    q = (request.query_params.get("q") or "").strip()
    if len(q) < 3:
        raise ValidationError({"q": "Type at least 3 characters."})
    return Response({"results": geo.geocode(q)})


def nearby_mandis(lat, lon, radius_km, crop=None, limit=20, recent_days=15):
    s, n, w, e = geo.bounding_box(lat, lon, radius_km)
    qs = Mandi.objects.filter(latitude__range=(s, n), longitude__range=(w, e)).select_related("district__state")
    if crop:
        qs = qs.filter(prices__crop=crop, prices__date__gte=daily.data_date() - timedelta(days=recent_days)).distinct()
    cands = []
    for m in qs:
        d = geo.haversine_km(lat, lon, m.latitude, m.longitude)
        if d <= radius_km:
            cands.append((d, m))
    cands.sort(key=lambda x: x[0])
    cands = cands[: max(limit * 2, 10)]
    roads = geo.road_distances((lat, lon), [(m.latitude, m.longitude) for _, m in cands])
    rows = []
    for (straight, m), road in zip(cands, roads):
        rows.append({**MandiSerializer(m).data, "straight_km": round(straight, 1), **road})
    rows.sort(key=lambda r: r["distance_km"])
    return rows[:limit]


@api_view(["GET"])
@throttle_classes([ExternalThrottle])
def nearby(request):
    lat, lon = _float(request, "lat"), _float(request, "lon")
    radius = _int(request, "radius", 50, 5, 300)
    limit = _int(request, "limit", 20, 1, 50)
    crop = _resolve(Crop, request.query_params.get("crop"))
    rows = nearby_mandis(lat, lon, radius, crop=crop, limit=limit)
    if crop and rows:
        by_mandi = defaultdict(list)
        for p in latest_prices(crop, mandi_ids=[r["id"] for r in rows]):
            by_mandi[p["mandi_id"]].append(p)
        for r in rows:
            ps = by_mandi.get(r["id"], [])
            r["price"] = max(ps, key=lambda p: (-p["days_old"], p["modal_price"])) if ps else None
    unlocated = Mandi.objects.filter(latitude__isnull=True).count()
    return Response({"origin": {"lat": lat, "lon": lon}, "radius_km": radius, "results": rows, "mandis_without_location": unlocated})


@api_view(["GET"])
@throttle_classes([ExternalThrottle])
def route(request):
    lat, lon = _float(request, "lat"), _float(request, "lon")
    m = get_object_or_404(Mandi, pk=request.query_params.get("mandi"))
    if not m.has_location:
        raise ValidationError({"mandi": "This mandi has no location yet."})
    r = geo.route((lat, lon), (m.latitude, m.longitude))
    r["osm_url"] = (
        f"https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route={lat}%2C{lon}%3B{m.latitude}%2C{m.longitude}"
    )
    r["google_maps_url"] = f"https://www.google.com/maps/dir/?api=1&origin={lat},{lon}&destination={m.latitude},{m.longitude}"
    return Response(r)


# ------------------------------------------------------------------ Module 3: profit
@api_view(["POST"])
@throttle_classes([ExternalThrottle])
def profit_calculate(request):
    ser = ProfitRequestSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    d = ser.validated_data
    origin = (d["origin"]["lat"], d["origin"]["lon"]) if d.get("origin") else None

    if d["mandi_ids"]:
        mandi_qs = list(Mandi.objects.filter(id__in=d["mandi_ids"]).select_related("district__state"))
    else:
        near = nearby_mandis(origin[0], origin[1], d["radius_km"], crop=d["crop"], limit=10, recent_days=7)
        mandi_qs = list(Mandi.objects.filter(id__in=[r["id"] for r in near]).select_related("district__state"))
        if not mandi_qs:
            return Response(
                {"detail": f"No mandi within {d['radius_km']} km reported {d['crop'].name} prices in the last 7 days. Try a larger radius."},
                status=status.HTTP_404_NOT_FOUND,
            )

    overrides = {}
    for k, v in (d.get("overrides") or {}).items():
        if str(k).isdigit():
            overrides[int(k)] = v

    result = profit.calculate(
        crop=d["crop"], quantity=d["quantity"], mandis=mandi_qs, origin=origin, vehicle=d.get("vehicle_type"),
        overrides_by_mandi=overrides,
        loading_per_qtl=d["loading_per_qtl"], unloading_per_qtl=d["unloading_per_qtl"],
        commission_pct=d["commission_pct"], market_fee_pct=d["market_fee_pct"], other_costs=d["other_costs"],
    )
    return Response(result)


# ------------------------------------------------------------------ Module 5: forecast
@api_view(["GET"])
@throttle_classes([ExternalThrottle])
def price_forecast(request):
    crop = _resolve(Crop, request.query_params.get("crop"))
    mandi = get_object_or_404(Mandi.objects.select_related("district"), pk=request.query_params.get("mandi"))
    if not crop:
        raise ValidationError({"crop": "Required."})
    run = forecast_svc.get_forecast(crop, mandi)

    hist_since = run.last_data_date - timedelta(days=60)
    hist = DailyPrice.objects.filter(crop=crop, mandi=mandi, date__gte=hist_since).values("date", "modal").order_by("date")
    body = {
        "crop": CropSerializer(crop).data,
        "mandi": {"id": mandi.id, "name": mandi.name, "district": mandi.district.name},
        "status": run.status,
        "message": run.message,
        "model": run.model_name or None,
        "mape": run.mape,
        "metrics": run.metrics,
        "data_points": run.n_points,
        "last_data_date": run.last_data_date,
        "generated_at": run.created_at,
        "history": [{"date": h["date"].isoformat(), "price": round(float(h["modal"]))} for h in hist],
        "predictions": [],
        "summary": None,
        "disclaimer": "Forecasts are statistical estimates from past prices, not guaranteed future prices.",
    }
    if run.status == "ok":
        preds = list(run.predictions.all())
        body["predictions"] = [
            {"date": p.prediction_date.isoformat(), "price": round(float(p.predicted_price)), "lower": round(float(p.lower)), "upper": round(float(p.upper))}
            for p in preds
        ]
        last_actual = body["history"][-1]["price"] if body["history"] else None
        p7, p15 = body["predictions"][6], body["predictions"][-1]
        if last_actual:
            chg = round((p7["price"] - last_actual) / last_actual * 100, 1)
            body["summary"] = {
                "last_actual": last_actual,
                "next_7_day": p7,
                "next_15_day": p15,
                "change_7d_pct": chg,
                "trend": "increasing" if chg > 2 else "decreasing" if chg < -2 else "stable",
            }
    return Response(body)


# ------------------------------------------------------------------ Module 6: farmer data
class MyCropsView(viewsets.ViewSet):
    permission_classes = [permissions.IsAuthenticated]

    def list(self, request):
        crops_ = Crop.objects.filter(usercrop__user=request.user)
        return Response(CropSerializer(crops_, many=True).data)

    def create(self, request):
        crop = _resolve(Crop, request.data.get("crop"))
        if not crop:
            raise ValidationError({"crop": "Required."})
        UserCrop.objects.get_or_create(user=request.user, crop=crop)
        return Response(CropSerializer(crop).data, status=status.HTTP_201_CREATED)

    def destroy(self, request, pk=None):
        UserCrop.objects.filter(user=request.user, crop_id=pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class FavoriteMandiViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = FavoriteMandiSerializer

    def get_queryset(self):
        return FavoriteMandi.objects.filter(user=self.request.user).select_related("mandi__district__state")

    def create(self, request, *args, **kwargs):
        mandi = get_object_or_404(Mandi, pk=request.data.get("mandi"))
        fav, _ = FavoriteMandi.objects.get_or_create(user=request.user, mandi=mandi)
        return Response(self.get_serializer(fav).data, status=status.HTTP_201_CREATED)


class OwnedViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return self.queryset.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class PriceAlertViewSet(OwnedViewSet):
    queryset = PriceAlert.objects.select_related("crop", "mandi")
    serializer_class = PriceAlertSerializer

    def perform_create(self, serializer):
        if PriceAlert.objects.filter(user=self.request.user, is_active=True).count() >= 25:
            raise ValidationError("You can have at most 25 active alerts.")
        serializer.save(user=self.request.user)


class SavedComparisonViewSet(OwnedViewSet):
    queryset = SavedComparison.objects.all()
    serializer_class = SavedComparisonSerializer
    http_method_names = ["get", "post", "delete"]


class NotificationViewSet(mixins.ListModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = NotificationSerializer

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)[:100] if self.action == "list" else Notification.objects.filter(user=self.request.user)

    @action(detail=False, methods=["post"])
    def read_all(self, request):
        Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ dashboard
@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def dashboard(request):
    from .dashboard import build_dashboard

    return Response(build_dashboard(request.user))
