from django.urls import path
from fuel_routing import views

urlpatterns = [
    path("health/", views.health_check, name="health-check"),
    path("route/", views.optimal_fuel_route, name="optimal-fuel-route"),
    path("fuel-route/", views.optimal_fuel_route, name="fuel-route-alias"),
    path("stations/", views.station_stats, name="station-stats"),
]
