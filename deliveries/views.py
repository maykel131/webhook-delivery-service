from rest_framework.generics import CreateAPIView, RetrieveAPIView

from .models import Delivery
from .serializers import DeliverySerializer


class CreateDeliveryView(CreateAPIView):
    serializer_class = DeliverySerializer


class DeliveryDetailView(RetrieveAPIView):
    queryset = Delivery.objects.prefetch_related("attempts")
    serializer_class = DeliverySerializer
