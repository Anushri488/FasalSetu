from django.contrib import admin

from . import models


@admin.register(models.State)
class StateAdmin(admin.ModelAdmin):
    list_display = ("name", "name_hi")
    search_fields = ("name",)


@admin.register(models.District)
class DistrictAdmin(admin.ModelAdmin):
    list_display = ("name", "state", "latitude", "longitude")
    list_filter = ("state",)
    search_fields = ("name",)


@admin.register(models.Mandi)
class MandiAdmin(admin.ModelAdmin):
    list_display = ("name", "district", "latitude", "longitude", "geo_precision", "is_enam")
    list_filter = ("geo_precision", "is_enam", "district__state")
    search_fields = ("name", "district__name")
    list_editable = ("latitude", "longitude", "is_enam")

    def save_model(self, request, obj, form, change):
        if {"latitude", "longitude"} & set(form.changed_data):
            obj.geo_precision = models.Mandi.GEO_MANUAL
        super().save_model(request, obj, form, change)


@admin.register(models.Crop)
class CropAdmin(admin.ModelAdmin):
    list_display = ("name", "name_hi", "category", "is_featured")
    list_filter = ("category", "is_featured")
    list_editable = ("name_hi", "category", "is_featured")
    search_fields = ("name", "name_hi")


@admin.register(models.MandiPrice)
class MandiPriceAdmin(admin.ModelAdmin):
    list_display = ("date", "crop", "mandi", "variety", "min_price", "max_price", "modal_price", "source")
    list_filter = ("source", "crop", "mandi__district__state")
    date_hierarchy = "date"
    search_fields = ("mandi__name", "crop__name")
    raw_id_fields = ("mandi", "crop")


@admin.register(models.VehicleType)
class VehicleTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "capacity_quintals", "rate_per_km", "min_charge", "return_trip_factor")


@admin.register(models.ForecastRun)
class ForecastRunAdmin(admin.ModelAdmin):
    list_display = ("created_at", "crop", "mandi", "status", "model_name", "mape", "n_points")
    list_filter = ("status", "model_name")


@admin.register(models.IngestionLog)
class IngestionLogAdmin(admin.ModelAdmin):
    list_display = ("started_at", "source", "status", "fetched", "updated", "skipped")
    readonly_fields = [f.name for f in models.IngestionLog._meta.fields]


@admin.register(models.PriceAlert)
class PriceAlertAdmin(admin.ModelAdmin):
    list_display = ("user", "crop", "mandi", "direction", "target_price", "is_active", "last_triggered_at")


admin.site.register(models.Notification)
admin.site.register(models.SavedComparison)
admin.site.site_header = "FasalSetu admin"
