import uuid

import pytest
from rest_framework.test import APIClient

from deliveries.models import Delivery

pytestmark = pytest.mark.django_db

VALID = {
    "url": "https://example.com/webhooks",
    "event_type": "order.shipped",
    "payload": {"order_id": 42},
}


@pytest.fixture
def api():
    return APIClient()


def test_creates_a_pending_delivery(api):
    response = api.post("/api/deliveries", VALID, format="json")

    assert response.status_code == 201
    assert response.data["status"] == "pending"
    assert response.data["attempts"] == []
    assert Delivery.objects.get().payload == {"order_id": 42}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("url", "not-a-url"),
        ("url", "ftp://example.com"),
        ("event_type", "bad\nheader"),
        ("payload", "text"),
        ("payload", {"note": "\u0000"}),
    ],
)
def test_rejects_invalid_data(api, field, value):
    response = api.post("/api/deliveries", {**VALID, field: value}, format="json")

    assert response.status_code == 400
    assert field in response.data
    assert not Delivery.objects.exists()


def test_client_cannot_choose_the_status(api):
    response = api.post("/api/deliveries", {**VALID, "status": "delivered"}, format="json")

    assert response.data["status"] == "pending"


def test_shows_the_attempt_history(api):
    delivery = Delivery.objects.create(**VALID)
    delivery.attempts.create(number=1, status_code=503)

    response = api.get(f"/api/deliveries/{delivery.id}")

    assert response.status_code == 200
    assert response.data["attempts"][0]["status_code"] == 503


def test_returns_404_for_unknown_delivery(api):
    assert api.get(f"/api/deliveries/{uuid.uuid4()}").status_code == 404
