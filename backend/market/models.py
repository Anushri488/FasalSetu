from django.conf import settings
from django.db import models


class State(models.Model):
    name = models.CharField(max_length=100, unique=True)
    name_hi = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class District(models.Model):
    state = models.ForeignKey(State, on_delete=models.CASCADE, related_name="districts")
    name = models.CharField(max_length=100)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)

    class Meta:
        ordering = ["name"]
        unique_together = [("state", "name")]

    def __str__(self):
        return f"{self.name}, {self.state.name}"


class Mandi(models.Model):
    """An APMC market yard as named by AGMARKNET."""

    GEO_NONE, GEO_MARKET, GEO_DISTRICT, GEO_MANUAL = "none", "market", "district", "manual"
    GEO_PRECISION = [
        (GEO_NONE, "Not geocoded"),
        (GEO_MARKET, "Market location"),
        (GEO_DISTRICT, "District centre (approximate)"),
        (GEO_MANUAL, "Set manually"),
    ]

    district = models.ForeignKey(District, on_delete=models.CASCADE, related_name="mandis")
    name = models.CharField(max_length=150)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    geo_precision = models.CharField(max_length=10, choices=GEO_PRECISION, default=GEO_NONE)
    geocode_attempted = models.BooleanField(default=False)
    is_enam = models.BooleanField(default=False, help_text="Integrated with e-NAM")

    class Meta:
        ordering = ["name"]
        unique_together = [("district", "name")]
        indexes = [models.Index(fields=["latitude", "longitude"])]

    def __str__(self):
        return f"{self.name} ({self.district.name})"

    @property
    def has_location(self):
        return self.latitude is not None and self.longitude is not None


class Crop(models.Model):
    """A commodity. `name` is the AGMARKNET commodity name (e.g. 'Paddy(Dhan)(Common)')."""

    CATEGORIES = [
        ("cereal", "Cereal"),
        ("pulse", "Pulse"),
        ("oilseed", "Oilseed"),
        ("vegetable", "Vegetable"),
        ("fruit", "Fruit"),
        ("spice", "Spice"),
        ("fibre", "Fibre"),
        ("other", "Other"),
    ]
    name = models.CharField(max_length=120, unique=True)
    name_hi = models.CharField(max_length=120, blank=True)
    category = models.CharField(max_length=20, choices=CATEGORIES, default="other")
    is_featured = models.BooleanField(default=False, help_text="Shown first in crop pickers")

    class Meta:
        ordering = ["-is_featured", "name"]

    def __str__(self):
        return self.name


class MandiPrice(models.Model):
    """One market-reported wholesale price record (₹ per quintal) for a day."""

    SOURCES = [("datagov", "data.gov.in / AGMARKNET"), ("csv", "CSV import"), ("demo", "Demo data")]

    # FK/date indexes are covered by the composite indexes below; skipping them
    # keeps the table small enough for free-tier PostgreSQL (500 MB).
    mandi = models.ForeignKey(Mandi, on_delete=models.CASCADE, related_name="prices", db_index=False)
    crop = models.ForeignKey(Crop, on_delete=models.CASCADE, related_name="prices", db_index=False)
    variety = models.CharField(max_length=120, blank=True, default="")
    grade = models.CharField(max_length=60, blank=True, default="")
    date = models.DateField()
    min_price = models.DecimalField(max_digits=10, decimal_places=2)
    max_price = models.DecimalField(max_digits=10, decimal_places=2)
    modal_price = models.DecimalField(max_digits=10, decimal_places=2)
    arrival_qty = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True, help_text="Arrivals in tonnes, if reported"
    )
    source = models.CharField(max_length=10, choices=SOURCES, default="datagov")
    fetched_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date"]
        constraints = [
            models.UniqueConstraint(
                fields=["mandi", "crop", "variety", "grade", "date"], name="uniq_price_record"
            )
        ]
        indexes = [
            models.Index(fields=["crop", "date"]),
            models.Index(fields=["crop", "mandi", "date"]),
            models.Index(fields=["date"]),
        ]

    def __str__(self):
        return f"{self.crop} @ {self.mandi} {self.date}: {self.modal_price}"


class DailyPrice(models.Model):
    """Compact long-term history: one row per crop + mandi + day.

    Built from MandiPrice (average modal across varieties, lowest min, highest
    max, whole rupees). Raw MandiPrice rows are kept only for recent days;
    trends and forecasting read from this table, so months of history fit in a
    free 500 MB PostgreSQL.
    """

    crop = models.ForeignKey(Crop, on_delete=models.CASCADE, db_index=False, related_name="+")
    mandi = models.ForeignKey(Mandi, on_delete=models.CASCADE, db_index=False, related_name="+")
    date = models.DateField()
    modal = models.PositiveIntegerField()
    low = models.PositiveIntegerField()
    high = models.PositiveIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["crop", "mandi", "date"], name="uniq_daily_price")]


class VehicleType(models.Model):
    """Hire rates used for transport estimates. Editable from Django admin."""

    name = models.CharField(max_length=60, unique=True)
    name_hi = models.CharField(max_length=60, blank=True)
    capacity_quintals = models.DecimalField(max_digits=7, decimal_places=2)
    rate_per_km = models.DecimalField(max_digits=7, decimal_places=2, help_text="₹ per km (loaded trip)")
    min_charge = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    return_trip_factor = models.DecimalField(
        max_digits=3, decimal_places=2, default=1.5,
        help_text="Multiplier for empty return leg (1 = one-way only, 2 = full round trip)",
    )

    class Meta:
        ordering = ["capacity_quintals"]

    def __str__(self):
        return self.name


class ForecastRun(models.Model):
    """One model fit for a crop+mandi series; stores validation metrics."""

    crop = models.ForeignKey(Crop, on_delete=models.CASCADE)
    mandi = models.ForeignKey(Mandi, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    last_data_date = models.DateField()
    n_points = models.PositiveIntegerField()
    model_name = models.CharField(max_length=40, blank=True)
    mape = models.FloatField(null=True, blank=True, help_text="Validation MAPE (%)")
    metrics = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=20,
        choices=[("ok", "OK"), ("insufficient", "Insufficient data"), ("low_accuracy", "Low accuracy")],
    )
    message = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["crop", "mandi", "-created_at"])]


class Prediction(models.Model):
    run = models.ForeignKey(ForecastRun, on_delete=models.CASCADE, related_name="predictions")
    crop = models.ForeignKey(Crop, on_delete=models.CASCADE)
    mandi = models.ForeignKey(Mandi, on_delete=models.CASCADE)
    prediction_date = models.DateField()
    predicted_price = models.DecimalField(max_digits=10, decimal_places=2)
    lower = models.DecimalField(max_digits=10, decimal_places=2)
    upper = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        ordering = ["prediction_date"]


class IngestionLog(models.Model):
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    source = models.CharField(max_length=30)
    params = models.JSONField(default=dict, blank=True)
    fetched = models.PositiveIntegerField(default=0)
    created = models.PositiveIntegerField(default=0)
    updated = models.PositiveIntegerField(default=0)
    skipped = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, default="running")
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-started_at"]


# --------------------------------------------------------------------- farmer data
class UserCrop(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="crops")
    crop = models.ForeignKey(Crop, on_delete=models.CASCADE)

    class Meta:
        unique_together = [("user", "crop")]


class FavoriteMandi(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favorite_mandis")
    mandi = models.ForeignKey(Mandi, on_delete=models.CASCADE)

    class Meta:
        unique_together = [("user", "mandi")]


class PriceAlert(models.Model):
    ABOVE, BELOW = "above", "below"
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="alerts")
    crop = models.ForeignKey(Crop, on_delete=models.CASCADE)
    mandi = models.ForeignKey(
        Mandi, null=True, blank=True, on_delete=models.CASCADE, help_text="Empty = any mandi in user's state"
    )
    target_price = models.DecimalField(max_digits=10, decimal_places=2)
    direction = models.CharField(max_length=5, choices=[(ABOVE, "Above"), (BELOW, "Below")], default=ABOVE)
    is_active = models.BooleanField(default=True)
    last_triggered_at = models.DateTimeField(null=True, blank=True)
    last_triggered_price_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class SavedComparison(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comparisons")
    title = models.CharField(max_length=150)
    payload = models.JSONField(help_text="Inputs sent to the profit calculator")
    result = models.JSONField(help_text="Calculator output at save time")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    title = models.CharField(max_length=200)
    body = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    alert = models.ForeignKey(PriceAlert, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-created_at"]
