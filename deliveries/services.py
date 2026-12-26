"""Decides which delivery to process and what happens after each attempt."""

from datetime import timedelta

import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Attempt, Delivery
from .sender import BlockedTarget, send


def claim_next_delivery() -> Delivery | None:
    """Reserve one due delivery.

    `skip_locked` lets many workers run together without picking the same row.
    The lock is released before the HTTP request. Until the lease expires,
    `next_attempt_at` keeps the other workers away.
    """
    now = timezone.now()

    with transaction.atomic():
        delivery = (
            Delivery.objects.select_for_update(skip_locked=True)
            .filter(status=Delivery.Status.PENDING, next_attempt_at__lte=now)
            .order_by("next_attempt_at")
            .first()
        )
        if delivery is None:
            return None

        delivery.attempt_count += 1
        delivery.next_attempt_at = now + timedelta(seconds=settings.WEBHOOK_LEASE_SECONDS)
        delivery.save(update_fields=["attempt_count", "next_attempt_at"])

    return delivery


def backoff(attempt_number: int) -> timedelta:
    """Double the wait after each failure: 10s, 20s, 40s, 80s..."""
    return timedelta(seconds=settings.WEBHOOK_BACKOFF_SECONDS * 2 ** (attempt_number - 1))


def attempt_delivery(delivery: Delivery) -> None:
    """Send a claimed delivery, record the attempt and set the next step."""
    status_code = None
    error = ""
    can_retry = delivery.attempt_count < settings.WEBHOOK_MAX_ATTEMPTS

    try:
        status_code = send(delivery)
    except BlockedTarget as exc:
        error = str(exc)
        can_retry = False
    except (requests.RequestException, OSError, ValueError) as exc:
        # OSError covers DNS failures and ValueError covers malformed host names.
        error = type(exc).__name__

    if status_code is not None and 200 <= status_code < 300:
        delivery.status = Delivery.Status.DELIVERED
        delivery.next_attempt_at = None
    elif can_retry:
        delivery.next_attempt_at = timezone.now() + backoff(delivery.attempt_count)
    else:
        delivery.status = Delivery.Status.FAILED
        delivery.next_attempt_at = None

    with transaction.atomic():
        Attempt.objects.create(
            delivery=delivery,
            number=delivery.attempt_count,
            status_code=status_code,
            error=error,
        )
        delivery.save(update_fields=["status", "next_attempt_at"])
