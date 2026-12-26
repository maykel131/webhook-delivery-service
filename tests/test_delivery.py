import hashlib
import hmac
from datetime import timedelta

import pytest
import requests
import responses
from django.db import connection
from django.utils import timezone

from deliveries.models import Delivery
from deliveries.services import attempt_delivery, claim_next_delivery

# 8.8.8.8 is a public address, so these tests do not need DNS. Requests are always mocked.
URL = "https://8.8.8.8/webhooks"


@pytest.fixture
def delivery(db):
    return create_delivery()


def create_delivery(**overrides):
    fields = {"url": URL, "event_type": "order.shipped", "payload": {"order_id": 42}}
    return Delivery.objects.create(**{**fields, **overrides})


def make_due(delivery):
    Delivery.objects.filter(pk=delivery.pk).update(next_attempt_at=timezone.now())


def run_once():
    claimed = claim_next_delivery()
    attempt_delivery(claimed)
    claimed.refresh_from_db()
    return claimed


@responses.activate
def test_successful_delivery(delivery):
    responses.post(URL, status=204)

    result = run_once()

    assert result.status == "delivered"
    assert result.next_attempt_at is None
    assert result.attempts.get().status_code == 204
    assert claim_next_delivery() is None


@responses.activate
def test_request_is_signed(delivery, settings):
    settings.WEBHOOK_SECRET = "test-secret"
    responses.post(URL)

    run_once()

    request = responses.calls[0].request
    message = request.headers["X-Webhook-Timestamp"].encode() + b"." + request.body
    expected = hmac.new(b"test-secret", message, hashlib.sha256).hexdigest()
    assert request.headers["X-Webhook-Signature"] == expected
    assert request.headers["X-Webhook-Id"] == str(delivery.id)


@responses.activate
def test_waits_longer_after_each_failure_and_then_gives_up(delivery, settings):
    settings.WEBHOOK_MAX_ATTEMPTS = 4
    settings.WEBHOOK_BACKOFF_SECONDS = 10
    responses.post(URL, status=503)

    for expected_wait in (10, 20, 40):
        result = run_once()
        wait = (result.next_attempt_at - timezone.now()).total_seconds()
        assert result.status == "pending"
        assert wait == pytest.approx(expected_wait, abs=2)
        assert claim_next_delivery() is None
        make_due(delivery)

    result = run_once()
    assert result.status == "failed"
    assert result.next_attempt_at is None
    assert result.attempts.count() == 4


@responses.activate
def test_retries_after_a_connection_error(delivery):
    responses.post(URL, body=requests.ConnectionError())

    result = run_once()

    assert result.status == "pending"
    assert result.attempts.get().error == "ConnectionError"


@pytest.mark.django_db
def test_malformed_host_does_not_crash_the_worker(settings):
    settings.WEBHOOK_ALLOW_PRIVATE_TARGETS = False
    create_delivery(url=f"https://{'é' * 70}.com/")

    result = run_once()

    assert result.status == "pending"
    assert result.attempts.get().error


@responses.activate
def test_does_not_follow_redirects(delivery):
    responses.post(URL, status=302, headers={"Location": "http://127.0.0.1/admin"})

    result = run_once()

    assert result.status == "pending"
    assert len(responses.calls) == 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url",
    ["http://127.0.0.1/", "http://10.0.0.1/", "http://169.254.169.254/", "http://[::1]/"],
)
@responses.activate
def test_blocks_private_addresses(url, settings):
    settings.WEBHOOK_ALLOW_PRIVATE_TARGETS = False
    create_delivery(url=url)

    result = run_once()

    assert result.status == "failed"
    assert len(responses.calls) == 0


def test_claimed_delivery_returns_after_the_lease_expires(delivery):
    """If a worker crashes, its delivery must not be lost."""
    assert claim_next_delivery() == delivery
    assert claim_next_delivery() is None

    expired = timezone.now() - timedelta(seconds=1)
    Delivery.objects.filter(pk=delivery.pk).update(next_attempt_at=expired)

    assert claim_next_delivery() == delivery


@pytest.mark.django_db(transaction=True)
def test_workers_skip_a_row_locked_by_another_worker():
    locked = create_delivery(next_attempt_at=timezone.now() - timedelta(minutes=1))
    free = create_delivery()

    other_worker = connection.copy()
    try:
        other_worker.set_autocommit(False)
        with other_worker.cursor() as cursor:
            cursor.execute(
                "SELECT id FROM deliveries_delivery WHERE id = %s FOR UPDATE", [locked.id]
            )
            assert claim_next_delivery() == free
    finally:
        other_worker.rollback()
        other_worker.close()
