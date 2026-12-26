from rest_framework.generics import ListCreateAPIView, RetrieveAPIView
from rest_framework.serializers import ChoiceField, Serializer

from .models import Delivery
from .serializers import DeliverySerializer


class DeliveryFilter(Serializer):
    status = ChoiceField(choices=Delivery.Status.choices, required=False)


class DeliveryListView(ListCreateAPIView):
    queryset = Delivery.objects.prefetch_related("attempts").order_by("-created_at", "id")
    serializer_class = DeliverySerializer

    def filter_queryset(self, queryset):
        filters = DeliveryFilter(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return queryset.filter(**filters.validated_data)


class DeliveryDetailView(RetrieveAPIView):
    queryset = Delivery.objects.prefetch_related("attempts")
    serializer_class = DeliverySerializer
