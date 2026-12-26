"""Builds, signs and sends one webhook request."""

import hashlib
import hmac
import ipaddress
import json
import socket
import time
from urllib.parse import urlsplit

import requests
from django.conf import settings

from .models import Delivery


class BlockedTarget(Exception):
    """The target is not a public address."""


def sign(timestamp: str, body: bytes) -> str:
    message = timestamp.encode() + b"." + body
    return hmac.new(settings.WEBHOOK_SECRET.encode(), message, hashlib.sha256).hexdigest()


def check_target(url: str) -> None:
    """Stop users from reaching our internal network through this service (SSRF)."""
    if settings.WEBHOOK_ALLOW_PRIVATE_TARGETS:
        return

    for *_, address in socket.getaddrinfo(urlsplit(url).hostname, None):
        if not ipaddress.ip_address(address[0]).is_global:
            raise BlockedTarget("Target is not a public address")


def send(delivery: Delivery) -> int:
    """Send the webhook and return the HTTP status code."""
    check_target(delivery.url)

    body = json.dumps(delivery.payload).encode()
    timestamp = str(int(time.time()))

    with requests.post(
        delivery.url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "X-Webhook-Id": str(delivery.id),
            "X-Webhook-Event": delivery.event_type,
            "X-Webhook-Timestamp": timestamp,
            "X-Webhook-Signature": sign(timestamp, body),
        },
        timeout=settings.WEBHOOK_TIMEOUT_SECONDS,
        # A redirect could lead to a private address, so it counts as a failure.
        allow_redirects=False,
        # Only the status code matters. This avoids downloading large responses.
        stream=True,
    ) as response:
        return response.status_code
