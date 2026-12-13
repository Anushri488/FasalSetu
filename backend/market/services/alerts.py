"""Evaluate price alerts against newly ingested prices and create notifications."""
from datetime import timedelta

from django.utils import timezone

from market.models import MandiPrice, Notification, PriceAlert
from market.services import clean


def check_alerts() -> int:
    today = timezone.localdate()
    since = today - timedelta(days=3)
    created = 0
    for alert in PriceAlert.objects.filter(is_active=True).select_related("crop", "mandi", "user__home_district"):
        qs = MandiPrice.objects.filter(crop=alert.crop, date__gte=since).select_related("mandi")
        if alert.mandi_id:
            qs = qs.filter(mandi=alert.mandi)
        elif alert.user.home_district_id:
            qs = qs.filter(mandi__district__state_id=alert.user.home_district.state_id)
        else:
            continue
        qs = clean.in_band(qs, alert.crop_id, "modal_price")
        if alert.last_triggered_price_date:
            qs = qs.filter(date__gt=alert.last_triggered_price_date)
        if alert.direction == PriceAlert.ABOVE:
            hit = qs.filter(modal_price__gte=alert.target_price).order_by("-modal_price").first()
        else:
            hit = qs.filter(modal_price__lte=alert.target_price).order_by("modal_price").first()
        if not hit:
            continue
        hi = alert.user.language == "hi"
        crop = (alert.crop.name_hi or alert.crop.name) if hi else alert.crop.name
        price = f"₹{hit.modal_price:,.0f}"
        if hi:
            word = "ऊपर" if alert.direction == PriceAlert.ABOVE else "नीचे"
            title = f"{crop}: {hit.mandi.name} में भाव {price}/क्विंटल"
            body = f"{hit.date:%d-%m-%Y} को {hit.mandi.name} मंडी में {crop} का मॉडल भाव {price} रहा, जो आपके लक्ष्य ₹{alert.target_price:,.0f} से {word} है।"
        else:
            word = "above" if alert.direction == PriceAlert.ABOVE else "below"
            title = f"{crop} at {price}/qtl in {hit.mandi.name}"
            body = f"On {hit.date:%d %b %Y}, {crop} modal price at {hit.mandi.name} was {price}, {word} your target of ₹{alert.target_price:,.0f}."
        Notification.objects.create(user=alert.user, title=title, body=body, alert=alert)
        alert.last_triggered_at = timezone.now()
        alert.last_triggered_price_date = hit.date
        alert.save(update_fields=["last_triggered_at", "last_triggered_price_date"])
        created += 1
    return created
