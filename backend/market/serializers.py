from decimal import Decimal

from rest_framework import serializers

from .models import (
    Crop, District, FavoriteMandi, Mandi, Notification, PriceAlert, SavedComparison, State, VehicleType,
)


class StateSerializer(serializers.ModelSerializer):
    class Meta:
        model = State
        fields = ["id", "name", "name_hi"]


class DistrictSerializer(serializers.ModelSerializer):
    class Meta:
        model = District
        fields = ["id", "name", "state"]


class CropSerializer(serializers.ModelSerializer):
    class Meta:
        model = Crop
        fields = ["id", "name", "name_hi", "category", "is_featured"]


class MandiSerializer(serializers.ModelSerializer):
    district = serializers.CharField(source="district.name")
    district_id = serializers.IntegerField(source="district.id")
    state = serializers.CharField(source="district.state.name")

    class Meta:
        model = Mandi
        fields = ["id", "name", "district", "district_id", "state", "latitude", "longitude", "geo_precision", "is_enam"]


class VehicleTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = VehicleType
        fields = ["id", "name", "name_hi", "capacity_quintals", "rate_per_km", "min_charge", "return_trip_factor"]


class PriceAlertSerializer(serializers.ModelSerializer):
    crop_name = serializers.CharField(source="crop.name", read_only=True)
    crop_name_hi = serializers.CharField(source="crop.name_hi", read_only=True)
    mandi_name = serializers.CharField(source="mandi.name", read_only=True, default=None)

    class Meta:
        model = PriceAlert
        fields = [
            "id", "crop", "crop_name", "crop_name_hi", "mandi", "mandi_name", "target_price", "direction",
            "is_active", "last_triggered_at", "created_at",
        ]
        read_only_fields = ["last_triggered_at", "created_at"]

    def validate_target_price(self, v):
        if v <= 0:
            raise serializers.ValidationError("Target price must be positive.")
        return v


class SavedComparisonSerializer(serializers.ModelSerializer):
    class Meta:
        model = SavedComparison
        fields = ["id", "title", "payload", "result", "created_at"]
        read_only_fields = ["created_at"]


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "title", "body", "is_read", "created_at"]
        read_only_fields = ["title", "body", "created_at"]


class FavoriteMandiSerializer(serializers.ModelSerializer):
    mandi_detail = MandiSerializer(source="mandi", read_only=True)

    class Meta:
        model = FavoriteMandi
        fields = ["id", "mandi", "mandi_detail"]


class ProfitOverrideSerializer(serializers.Serializer):
    modal_price = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, min_value=1)
    transport_cost = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, min_value=0)
    distance_km = serializers.FloatField(required=False, min_value=0, max_value=3000)
    variety = serializers.CharField(required=False, allow_blank=True)


class LatLonSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=6, max_value=38)
    lon = serializers.FloatField(min_value=68, max_value=98)


class ProfitRequestSerializer(serializers.Serializer):
    crop = serializers.PrimaryKeyRelatedField(queryset=Crop.objects.all())
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.1"), max_value=100000)
    mandi_ids = serializers.ListField(child=serializers.IntegerField(), required=False, default=list, max_length=25)
    origin = LatLonSerializer(required=False, allow_null=True)
    radius_km = serializers.IntegerField(required=False, default=100, min_value=5, max_value=500)
    vehicle_type = serializers.PrimaryKeyRelatedField(queryset=VehicleType.objects.all(), required=False, allow_null=True)
    loading_per_qtl = serializers.DecimalField(max_digits=8, decimal_places=2, default=0, min_value=0)
    unloading_per_qtl = serializers.DecimalField(max_digits=8, decimal_places=2, default=0, min_value=0)
    commission_pct = serializers.DecimalField(max_digits=5, decimal_places=2, default=0, min_value=0, max_value=20)
    market_fee_pct = serializers.DecimalField(max_digits=5, decimal_places=2, default=0, min_value=0, max_value=20)
    other_costs = serializers.DecimalField(max_digits=12, decimal_places=2, default=0, min_value=0)
    overrides = serializers.DictField(child=ProfitOverrideSerializer(), required=False, default=dict)

    def validate(self, data):
        if not data.get("mandi_ids") and not data.get("origin"):
            raise serializers.ValidationError("Select at least one mandi, or share your location to compare nearby mandis.")
        return data
