from django.urls import include, path

from routing.views import HealthView

urlpatterns = [
    path("", HealthView.as_view()),
    path("api/", include("routing.urls")),
]
