from django.http import JsonResponse
from django.urls import path

from deliveries.views import CreateDeliveryView, DeliveryDetailView

urlpatterns = [
    path("health", lambda request: JsonResponse({"status": "ok"})),
    path("api/deliveries", CreateDeliveryView.as_view()),
    path("api/deliveries/<uuid:pk>", DeliveryDetailView.as_view()),
]
