# Webhook Delivery Service

A small **Django** service that sends webhooks and retries when the receiver is down.

Many products notify other systems when something happens, such as "order shipped". Networks fail and servers go offline, so sending the request once is not enough. This service stores each webhook, retries it with longer waits, and keeps a history of every attempt.

See it in action: **[webhook-delivery-dashboard](https://github.com/maykel131/webhook-delivery-dashboard)**, a React app that uses this API.

> This is a portfolio project. It is not running in production.

## Run it

You only need Docker:

```bash
docker compose up --build
```

This starts the API, a worker, PostgreSQL, and a **fake receiver that fails twice and then accepts** each webhook.

## Try it

**1. Create a delivery**

```bash
curl -X POST http://localhost:8000/api/deliveries \
  -H 'Content-Type: application/json' \
  -d '{"url": "http://receiver.test:9000/", "event_type": "order.shipped", "payload": {"order_id": 42}}'
```

**2. Wait about 10 seconds and check the history** (use the `id` from the response)

```bash
curl http://localhost:8000/api/deliveries/DELIVERY_ID
```

```json
{
  "status": "delivered",
  "attempts": [
    {"number": 1, "status_code": 503},
    {"number": 2, "status_code": 503},
    {"number": 3, "status_code": 200}
  ]
}
```

*(Some fields are omitted here.)*

## How it works

```mermaid
flowchart LR
    Client -->|POST /api/deliveries| API
    API -->|save| DB[(PostgreSQL)]
    Worker -->|claim due delivery| DB
    Worker -->|signed request| Receiver
    Worker -->|save attempt| DB
```

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/deliveries` | Create a delivery |
| `GET` | `/api/deliveries?status=failed` | List deliveries, newest first. The filter is optional |
| `GET` | `/api/deliveries/{id}` | Show its status and attempts |

A delivery is `pending`, `delivered`, or `failed` (after 5 attempts by default).

## Technical decisions

- **PostgreSQL as the queue.** `SELECT ... FOR UPDATE SKIP LOCKED` lets several workers run together without taking the same delivery. One less service to operate, and enough for this size.
- **No database lock during HTTP requests.** A worker reserves a delivery for 60 seconds and releases the lock before sending. If the worker crashes, another one takes over. See [`services.py`](deliveries/services.py).
- **Exponential backoff.** Waits double after each failure (10s, 20s, 40s, 80s), so a struggling receiver has time to recover.
- **Signed requests.** Each request has an HMAC-SHA256 signature of the timestamp and body, so receivers can verify who sent it.
- **Private addresses are blocked.** Users choose the URL, so without this check they could reach internal services (SSRF). The local demo turns this off to reach the fake receiver.

**Delivery is at least once, not exactly once.** If a worker crashes after sending but before saving the result, the webhook is sent again. Receivers should use the `X-Webhook-Id` header to ignore duplicates.

## Request headers

| Header | Content |
|---|---|
| `X-Webhook-Id` | Same value on every retry |
| `X-Webhook-Event` | Event type |
| `X-Webhook-Timestamp` | Unix time of this attempt |
| `X-Webhook-Signature` | HMAC-SHA256 of `timestamp.body` |

## Tests

```bash
docker compose run --rm api pytest
```

## What is missing for production

- API authentication and one secret per customer.
- Protection against DNS rebinding: the address is checked just before the request, but the host name is resolved again when connecting.
- Random jitter in the retry times.
- Metrics and alerts for failed deliveries.
