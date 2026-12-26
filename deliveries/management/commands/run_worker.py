import signal
import time

from django.core.management.base import BaseCommand

from deliveries.services import attempt_delivery, claim_next_delivery


class Command(BaseCommand):
    help = "Send pending webhooks until stopped"

    running = True

    def stop(self, *args):
        """Finish the current delivery before exiting."""
        self.running = False

    def handle(self, *args, **options):
        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)
        self.stdout.write("Worker started")

        while self.running:
            delivery = claim_next_delivery()
            if delivery is None:
                time.sleep(0.5)
                continue

            attempt_delivery(delivery)
            self.stdout.write(f"{delivery.id} attempt {delivery.attempt_count}: {delivery.status}")
