from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter(trailing_slash=True)
router.register("me/crops", views.MyCropsView, basename="my-crops")
router.register("me/favorites", views.FavoriteMandiViewSet, basename="favorites")
router.register("alerts", views.PriceAlertViewSet, basename="alerts")
router.register("comparisons", views.SavedComparisonViewSet, basename="comparisons")
router.register("notifications", views.NotificationViewSet, basename="notifications")

urlpatterns = [
    path("meta/", views.meta),
    path("crops/", views.crops),
    path("states/", views.states),
    path("districts/", views.districts),
    path("mandis/", views.mandis),
    path("mandis/nearby/", views.nearby),
    path("mandis/<int:pk>/", views.mandi_detail),
    path("vehicles/", views.vehicles),
    path("geocode/", views.geocode),
    path("route/", views.route),
    path("prices/", views.prices),
    path("prices/history/", views.price_history),
    path("prices/forecast/", views.price_forecast),
    path("profit/calculate/", views.profit_calculate),
    path("dashboard/", views.dashboard),
] + router.urls
