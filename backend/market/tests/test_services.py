from datetime import timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from market.models import Crop, District, Mandi, MandiPrice, Notification, PriceAlert, State, VehicleType
from market.services import profit
from market.services.alerts import check_alerts
from market.services.datagov import CleanStats, normalise


class NormaliseTests(TestCase):
    def rec(self, **kw):
        base = {"state": "Uttar Pradesh", "district": "Kannauj", "market": "Kannauj", "commodity": "Potato",
                "variety": "Local", "grade": "FAQ", "arrival_date": "01/02/2024",
                "min_price": "1200", "max_price": "1800", "modal_price": "1500"}
        base.update(kw)
        return base

    def test_valid(self):
        r = normalise(self.rec(), CleanStats())
        self.assertEqual(r.modal_price, Decimal("1500"))
        self.assertEqual(r.date.isoformat(), "2024-02-01")

    def test_capitalised_keys_from_history_resource(self):
        raw = {k.title(): v for k, v in self.rec().items()}
        raw["Arrival_Date"] = raw.pop("Arrival_Date", "01/02/2024")
        self.assertIsNotNone(normalise(raw, CleanStats()))

    def test_rejects_zero_modal_and_swaps_min_max(self):
        s = CleanStats()
        self.assertIsNone(normalise(self.rec(modal_price="0"), s))
        r = normalise(self.rec(min_price="1800", max_price="1200"), s)
        self.assertEqual((r.min_price, r.max_price), (Decimal("1200"), Decimal("1800")))

    def test_rejects_modal_far_outside_range(self):
        self.assertIsNone(normalise(self.rec(modal_price="150000"), CleanStats()))

    def test_clamps_absurd_max(self):
        """Modal 558 with max 3500 is a typo: max is pulled back to 3x modal, the row is kept."""
        s = CleanStats()
        r = normalise(self.rec(min_price="550", max_price="3500", modal_price="558"), s)
        self.assertEqual((r.min_price, r.max_price), (Decimal("550"), Decimal("1674.00")))
        self.assertEqual((s.skipped, s.reasons.get("range_clamped")), (0, 1))


class Fixture(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.today = timezone.localdate()
        s = State.objects.create(name="Uttar Pradesh")
        d = District.objects.create(state=s, name="Kannauj")
        self.a = Mandi.objects.create(district=d, name="A", latitude=27.0, longitude=79.9)
        self.b = Mandi.objects.create(district=d, name="B", latitude=27.5, longitude=80.5)
        self.wheat = Crop.objects.create(name="Wheat")
        for m, price in ((self.a, 2500), (self.b, 2650)):
            MandiPrice.objects.create(mandi=m, crop=self.wheat, date=self.today, min_price=price, max_price=price, modal_price=price)
        self.user = User.objects.create_user(phone="9876543210", password="secret123", name="Ram", home_district=d)


class ProfitTests(Fixture):
    def test_example_from_spec(self):
        """50 qtl wheat: A @2500 with ₹1000 transport vs B @2650 with ₹5000 -> B better by ₹3500."""
        res = profit.calculate(
            crop=self.wheat, quantity=50, mandis=[self.a, self.b],
            overrides_by_mandi={self.a.id: {"transport_cost": 1000}, self.b.id: {"transport_cost": 5000}},
            loading_per_qtl=0, unloading_per_qtl=0, commission_pct=0, market_fee_pct=0, other_costs=0,
        )
        self.assertEqual([o["net_realization"] for o in res["options"]], [127500, 124000])
        self.assertEqual(res["recommendation"]["mandi"], "B")
        self.assertEqual(res["recommendation"]["gain_vs_next"], 3500)

    def test_vehicle_trips_and_min_charge(self):
        v = VehicleType(name="t", capacity_quintals=40, rate_per_km=10, min_charge=800, return_trip_factor=1)
        t = profit.transport_cost(50, Decimal(90), v)
        self.assertEqual(t["trips"], 3)
        self.assertEqual(t["cost"], 2400)  # max(800, 500) * 3


class ApiTests(Fixture):
    def test_prices_endpoint(self):
        r = APIClient().get("/api/prices/", {"crop": "Wheat", "state": "Uttar Pradesh"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["prices"][0]["market"], "B")
        self.assertEqual(r.data["summary"]["highest"], 2650)

    def test_forecast_insufficient_data(self):
        r = APIClient().get("/api/prices/forecast/", {"crop": self.wheat.id, "mandi": self.a.id})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["status"], "insufficient")
        self.assertEqual(r.data["predictions"], [])

    def test_register_login_and_dashboard(self):
        c = APIClient()
        r = c.post("/api/auth/register/", {"phone": "9123456789", "name": "Sita", "password": "kheti2024"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        r = c.post("/api/auth/token/", {"phone": "9123456789", "password": "kheti2024"}, format="json")
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        self.assertEqual(c.post("/api/me/crops/", {"crop": self.wheat.id}, format="json").status_code, 201)
        r = c.get("/api/dashboard/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["crops"][0]["crop"]["name"], "Wheat")

    def test_alerts_are_private(self):
        PriceAlert.objects.create(user=self.user, crop=self.wheat, target_price=2000)
        other = User.objects.create_user(phone="9000000001", password="x12345678", name="Other")
        c = APIClient()
        c.force_authenticate(other)
        self.assertEqual(c.get("/api/alerts/").data, [])


class AlertTests(Fixture):
    def test_alert_triggers_once(self):
        PriceAlert.objects.create(user=self.user, crop=self.wheat, mandi=self.b, target_price=2600)
        self.assertEqual(check_alerts(), 1)
        self.assertEqual(check_alerts(), 0)
        self.assertEqual(Notification.objects.count(), 1)


@override_settings(FORECAST_MIN_POINTS=60, FORECAST_MAX_MAPE=50)
class ForecastTests(Fixture):
    def test_forecast_on_smooth_series(self):
        import math
        for i in range(1, 200):
            day = self.today - timedelta(days=i)
            p = 2000 + 200 * math.sin(i / 20)
            MandiPrice.objects.create(mandi=self.a, crop=self.wheat, date=day, min_price=p, max_price=p, modal_price=p)
        from market.services import daily
        daily.rebuild(self.today - timedelta(days=300), self.today)
        from market.services.forecast import run_forecast
        run = run_forecast(self.wheat, self.a)
        self.assertEqual(run.status, "ok", run.message)
        self.assertEqual(run.predictions.count(), 15)
        p = run.predictions.first()
        self.assertLessEqual(p.lower, p.predicted_price)
        self.assertGreaterEqual(p.upper, p.predicted_price)


class DailyHistoryTests(Fixture):
    def test_rebuild_averages_varieties_and_prune_keeps_history(self):
        from django.core.management import call_command
        from market.models import DailyPrice
        from market.services import daily
        old = self.today - timedelta(days=40)
        MandiPrice.objects.create(mandi=self.a, crop=self.wheat, variety="X", date=old, min_price=2000, max_price=2400, modal_price=2200)
        MandiPrice.objects.create(mandi=self.a, crop=self.wheat, variety="Y", date=old, min_price=2100, max_price=2600, modal_price=2400)
        daily.rebuild(old, self.today)
        d = DailyPrice.objects.get(crop=self.wheat, mandi=self.a, date=old)
        self.assertEqual((d.modal, d.low, d.high), (2300, 2000, 2600))
        # Raw rows older than 30 days are dropped, the daily row stays.
        call_command("prune_prices", keep_days=30, history_days=0)
        self.assertFalse(MandiPrice.objects.filter(date=old).exists())
        self.assertTrue(DailyPrice.objects.filter(date=old).exists())

    def test_history_endpoint_reads_daily_table(self):
        from market.services import daily
        daily.rebuild(self.today, self.today)
        r = APIClient().get("/api/prices/history/", {"crop": self.wheat.id, "mandi": self.b.id, "days": 30})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["mandis"][0]["series"][0]["modal"], 2650)


class OutlierTests(Fixture):
    def test_tenfold_price_is_left_out(self):
        """One mandi reporting ~10x the national price (an extra zero) is ignored."""
        from market.services import daily
        st, d = self.a.district.state, self.a.district
        for i in range(40):
            m = Mandi.objects.create(district=d, name=f"M{i}")
            MandiPrice.objects.create(mandi=m, crop=self.wheat, date=self.today, min_price=2400, max_price=2700, modal_price=2550)
        bad = Mandi.objects.create(district=d, name="Typo")
        MandiPrice.objects.create(mandi=bad, crop=self.wheat, date=self.today, min_price=25500, max_price=25500, modal_price=25500)
        daily.rebuild(self.today, self.today)
        r = APIClient().get("/api/prices/", {"crop": self.wheat.id, "state": st.id})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("Typo", [p["market"] for p in r.data["prices"]])
        self.assertLess(r.data["summary"]["highest"], 3000)
        h = APIClient().get("/api/prices/history/", {"crop": self.wheat.id, "state": st.id, "days": 7})
        self.assertLess(h.data["mandis"][0]["stats"]["highest"], 3000)


class PausedFetchTests(Fixture):
    def test_site_keeps_last_data_when_fetching_stops(self):
        """If no new prices arrive for weeks, lists and pruning count back from the newest data, not today."""
        from django.core.cache import cache
        from django.core.management import call_command
        from django.db.models import F
        MandiPrice.objects.update(date=F("date") - timedelta(days=40))
        cache.clear()
        call_command("prune_prices", keep_days=20, history_days=120)
        self.assertEqual(MandiPrice.objects.count(), 2)
        r = APIClient().get("/api/prices/", {"crop": self.wheat.id})
        self.assertEqual(r.data["count"], 2)
        self.assertEqual(r.data["prices"][0]["days_old"], 40)  # the real age is still shown
