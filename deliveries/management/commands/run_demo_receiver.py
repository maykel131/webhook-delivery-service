import hmac
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from django.core.management.base import BaseCommand

from deliveries.sender import sign

FAILURES_BEFORE_SUCCESS = 2
calls = Counter()


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        expected = sign(self.headers["X-Webhook-Timestamp"], body)

        if not hmac.compare_digest(expected, self.headers["X-Webhook-Signature"]):
            status = 401
        else:
            webhook_id = self.headers["X-Webhook-Id"]
            calls[webhook_id] += 1
            status = 503 if calls[webhook_id] <= FAILURES_BEFORE_SUCCESS else 200

        self.send_response(status)
        self.end_headers()


class Command(BaseCommand):
    help = "Fake customer server: fails twice for each webhook, then accepts it"

    def handle(self, *args, **options):
        self.stdout.write("Demo receiver listening on port 9000")
        ThreadingHTTPServer(("0.0.0.0", 9000), Handler).serve_forever()
