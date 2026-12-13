from rest_framework import generics, permissions, serializers
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth.password_validation import validate_password

from market.models import District

from .models import User


class UserSerializer(serializers.ModelSerializer):
    home_district = serializers.PrimaryKeyRelatedField(queryset=District.objects.all(), required=False, allow_null=True)
    home_district_name = serializers.CharField(source="home_district.name", read_only=True, default=None)
    home_state_id = serializers.IntegerField(source="home_district.state_id", read_only=True, default=None)

    class Meta:
        model = User
        fields = [
            "id", "phone", "name", "language", "village", "home_district", "home_district_name", "home_state_id",
            "latitude", "longitude",
        ]
        read_only_fields = ["id", "phone"]

    def validate(self, data):
        lat, lon = data.get("latitude"), data.get("longitude")
        if lat is not None and not (6 <= lat <= 38):
            raise serializers.ValidationError({"latitude": "Location must be in India."})
        if lon is not None and not (68 <= lon <= 98):
            raise serializers.ValidationError({"longitude": "Location must be in India."})
        return data


class RegisterSerializer(UserSerializer):
    password = serializers.CharField(write_only=True, min_length=6)

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ["password"]
        read_only_fields = ["id"]

    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, data):
        return User.objects.create_user(**data)

    def to_representation(self, user):
        refresh = RefreshToken.for_user(user)
        return {"user": UserSerializer(user).data, "access": str(refresh.access_token), "refresh": str(refresh)}


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user
