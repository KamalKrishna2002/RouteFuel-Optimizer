from django.urls import include, path

urlpatterns = [
    path("api/", include("fuel_routing.urls")),
]
