import json

from django.core.validators import URLValidator
from rest_framework import serializers

from .models import Attempt, Delivery


class AttemptSerializer(serializers.ModelSerializer):
    class Meta:
        model = Attempt
        fields = ["number", "status_code", "error", "created_at"]


class DeliverySerializer(serializers.ModelSerializer):
    url = serializers.CharField(
        max_length=2000, validators=[URLValidator(schemes=["http", "https"])]
    )
    event_type = serializers.RegexField(r"^[a-z0-9_.]+\Z", max_length=100)
    payload = serializers.DictField()
    attempts = AttemptSerializer(many=True, read_only=True)

    class Meta:
        model = Delivery
        fields = [
            "id",
            "url",
            "event_type",
            "payload",
            "status",
            "next_attempt_at",
            "created_at",
            "attempts",
        ]
        read_only_fields = ["status", "next_attempt_at"]

    def validate_payload(self, payload):
        if "\\u0000" in json.dumps(payload):
            raise serializers.ValidationError("Null characters are not supported.")
        return payload
