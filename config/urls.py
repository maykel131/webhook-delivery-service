from django.http import JsonResponse
from django.urls import path

from deliveries.views import DeliveryDetailView, DeliveryListView

urlpatterns = [
    path("health", lambda request: JsonResponse({"status": "ok"})),
    path("api/deliveries", DeliveryListView.as_view()),
    path("api/deliveries/<uuid:pk>", DeliveryDetailView.as_view()),
]
