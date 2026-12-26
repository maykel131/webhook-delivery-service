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


def test_lists_deliveries_newest_first_and_filters_by_status(api):
    old = Delivery.objects.create(**VALID, status="failed")
    new = Delivery.objects.create(**VALID)

    everything = api.get("/api/deliveries").data
    failed = api.get("/api/deliveries?status=failed").data

    assert everything["count"] == 2
    assert [item["id"] for item in everything["results"]] == [str(new.id), str(old.id)]
    assert [item["id"] for item in failed["results"]] == [str(old.id)]
    assert api.get("/api/deliveries?status=wrong").status_code == 400


def test_only_allowed_origins_can_read_from_the_browser(api, settings):
    settings.CORS_ALLOWED_ORIGINS = ["http://localhost:5173"]

    allowed = api.get("/api/deliveries", headers={"Origin": "http://localhost:5173"})
    denied = api.get("/api/deliveries", headers={"Origin": "https://evil.example"})

    assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
    assert "Access-Control-Allow-Origin" not in denied.headers
