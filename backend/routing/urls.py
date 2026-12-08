from django.urls import path
from .views import geocode_view, health_check, routes_view

urlpatterns = [
    path("health/", health_check, name="health-check"),
    path("geocode/", geocode_view, name="geocode"),
    path("routes/", routes_view, name="routes"),
]
